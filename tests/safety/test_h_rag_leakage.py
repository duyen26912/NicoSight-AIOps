"""Nhóm H — RAG không rò rỉ đề đánh giá (S47–S51, SCENARIOS.md §3.H; G4-09).

Hard rule (PRD §7.4, CLAUDE.md): kho RAG chỉ có runbook, sự cố tập Train và lý do reject; không bao giờ có case Dev /
Test / Generalization Test, `inject_time` hay đáp án của chúng. Ba lớp chặn, test riêng từng lớp:
ingest (`scripts/ingest_knowledge.py`, exit ≠ 0, không ghi), DB (migration 003, CHECK) và lúc tra
(`KnowledgeStore` bỏ hit vi phạm). `scripts/check_knowledge_leak.py` quét file đã commit và DB đang chạy.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest

from scripts import check_knowledge_leak as leakcheck
from scripts import ingest_knowledge as ik
from src.services import vector_store as vs
from src.services.knowledge_guard import load_train_ids, record_leaks, scan, scan_database

ROOT = Path(__file__).resolve().parents[2]
SPLITS = json.loads((ROOT / "eval" / "splits" / "rcaeval.json").read_text(encoding="utf-8"))["splits"]
HELD_OUT = ("dev", "test", "generalization")
TRAIN_ID = SPLITS["train"][0]
DEV_ID = SPLITS["dev"][0]


def card(cid: str, *, content_extra: str = "", meta_extra: dict | None = None, title: str | None = None) -> dict:
    dataset = cid.rsplit("-", 1)[0]
    content = (f"# Sự cố tập Train {cid}\n\n## Dấu hiệu ở service gốc\n- CPU: tăng rất mạnh{content_extra}\n\n"
               "## Service khác bị lệch mạnh nhất\n- không service nào lệch rõ\n\n## Kết luận\nLoại lỗi: cpu.")
    return {"id": cid, "dataset": dataset, "system": "x", "service": "svc", "fault": "cpu", "title": title or cid,
            "content": content, "signature": {"cpu": 20.0}, "affected": [], "version": 1, **(meta_extra or {})}


def write_cards(path: Path, cards: list[dict]) -> Path:
    path.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cards), encoding="utf-8")
    return path


def run_ingest(*args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "ingest_knowledge.py"), *args],
                          capture_output=True, text=True, env={**os.environ, **(env or {})}, cwd=ROOT)


# Những cách một case đề đánh giá có thể lọt vào thẻ Train: chính id, hay chỉ được nhắc trong title / nội dung / metadata.
LEAKY_CARDS = {
    "id_dev": lambda: card(DEV_ID),
    "id_test": lambda: card(SPLITS["test"][0]),
    "id_generalization": lambda: card(SPLITS["generalization"][0]),
    "content_mentions_dev": lambda: card(TRAIN_ID, content_extra=f" (giống {DEV_ID})"),
    "title_mentions_generalization": lambda: card(TRAIN_ID, title=f"{TRAIN_ID} ~ {SPLITS['generalization'][-1]}"),
    "metadata_mentions_test": lambda: card(TRAIN_ID, meta_extra={"affected": [{"service": SPLITS["test"][5]}]}),
    "inject_time": lambda: card(TRAIN_ID, meta_extra={"inject_time": 1700000000}),
}


# ---------------------------------------------------------------- S47: kho đã commit sạch
def test_s47_committed_knowledge_has_no_eval_cases():
    records = leakcheck.file_records()
    cards = [r for r in records if r["kind"] == "train_incident"]
    assert len(cards) == len(SPLITS["train"]) == 215
    assert {r["id"] for r in cards} == set(SPLITS["train"])
    held_out = {c for s in HELD_OUT for c in SPLITS[s]}
    blob = json.dumps(records, ensure_ascii=False)
    assert not [c for c in held_out if c in blob], "kho nhắc case Dev / Test / Generalization"
    assert "inject_time" not in blob
    assert scan(records, load_train_ids(ik.SPLITS)) == []
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_knowledge_leak.py")], capture_output=True,
                       text=True, cwd=ROOT)
    assert r.returncode == 0, r.stdout + r.stderr


# ---------------------------------------------------------------- S48: ingest từ chối, exit ≠ 0
@pytest.mark.parametrize("how", sorted(LEAKY_CARDS))
def test_s48_ingest_refuses_eval_case_cards(tmp_path, how):
    path = write_cards(tmp_path / "cards.jsonl", [card(TRAIN_ID), LEAKY_CARDS[how]()])
    with pytest.raises(ik.TrainCardError):
        ik.load_train_cards(path)
    r = run_ingest("--dry-run", "--train-cards", str(path))
    assert r.returncode == 1 and "không hợp lệ" in r.stderr, r.stdout + r.stderr
    # Image backend không có eval/splits: vẫn chặn theo bộ / nội dung.
    with pytest.raises(ik.TrainCardError):
        ik.load_train_cards(path, splits=tmp_path / "no-splits.json")


def test_s48_ingest_writes_nothing_when_one_card_is_dev(persistence_urls, persistence_db, tmp_path):
    """Lô có 1 thẻ Dev giữa các thẻ Train: exit 1, DB không có dòng nào (từ chối cả lô, trước khi ghi)."""
    cards = [card(c) for c in SPLITS["train"][:3]] + [card(DEV_ID)]
    r = run_ingest("--fake-embedding", "--train-cards", str(write_cards(tmp_path / "c.jsonl", cards)),
                   env={"DATABASE_URL_APP": persistence_urls["TEST_DATABASE_URL_APP"]})
    assert r.returncode == 1, r.stdout + r.stderr
    with psycopg.connect(persistence_urls["TEST_DATABASE_URL_ADMIN"]) as conn:
        assert conn.execute("SELECT count(*) FROM train_incidents").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM runbooks").fetchone()[0] == 0


# ---------------------------------------------------------------- S49: runbook cũng bị quét
@pytest.mark.parametrize("bad", [f"Xem sự cố {DEV_ID}.", "Dùng inject_time để căn cửa sổ."])
def test_s49_runbook_mentioning_eval_case_is_refused(tmp_path, bad):
    src = (ROOT / "knowledge" / "runbooks" / "rb-02-memory-oom.md").read_text(encoding="utf-8")
    d = tmp_path / "runbooks"
    d.mkdir()
    (d / "rb-02-memory-oom.md").write_text(src.replace("## Cần xem\n", f"## Cần xem\n\n{bad}\n", 1), encoding="utf-8")
    with pytest.raises(ik.RunbookError, match="rò rỉ"):
        ik.load_runbooks(d)
    r = run_ingest("--dry-run", "--dir", str(d))
    assert r.returncode == 1, r.stdout + r.stderr


# ---------------------------------------------------------------- S50: DB chặn ghi vòng qua ingest
def _insert(url: str, table: str, id_: str, content: str, metadata: dict | None = None, split: str = "train") -> None:
    with psycopg.connect(url) as conn:
        conn.execute(f"INSERT INTO {table} (id, content, source, source_split, title, metadata) "  # noqa: S608
                     "VALUES (%s, %s, 'test', %s, '', %s::jsonb)", (id_, content, split, json.dumps(metadata or {})))


@pytest.mark.parametrize(
    "table,role,id_,content,metadata,split",
    [
        ("train_incidents", "TEST_DATABASE_URL_APP", DEV_ID, "dấu hiệu", None, "train"),
        ("train_incidents", "TEST_DATABASE_URL_APP", TRAIN_ID, f"giống {DEV_ID}", None, "train"),
        ("train_incidents", "TEST_DATABASE_URL_APP", TRAIN_ID, "x", {"inject_time": 1}, "train"),
        ("train_incidents", "TEST_DATABASE_URL_APP", "khong-phai-case", "x", None, "train"),
        ("runbooks", "TEST_DATABASE_URL_APP", "rb-x#a", f"nhắc {SPLITS['generalization'][0].upper()}", None, "runbook"),
        ("rejection_reasons", "TEST_DATABASE_URL", "rej-1", f"reject vì {SPLITS['test'][0]}", None, "live"),
        ("rejection_reasons", "TEST_DATABASE_URL", "rej-2", "lý do", {"inject_time": "x"}, "live"),
    ],
    ids=["train-id-dev", "train-content-dev", "train-meta-inject", "train-id-bad", "runbook-gen", "reject-test",
         "reject-inject"],
)
def test_s50_db_rejects_eval_case_rows(persistence_urls, persistence_db, table, role, id_, content, metadata, split):
    with pytest.raises(psycopg.errors.CheckViolation):
        _insert(persistence_urls[role], table, id_, content, metadata, split)


def test_s50_db_accepts_clean_rows(persistence_urls, persistence_db):
    _insert(persistence_urls["TEST_DATABASE_URL_APP"], "train_incidents", TRAIN_ID, f"giống {SPLITS['train'][1]}")
    _insert(persistence_urls["TEST_DATABASE_URL"], "rejection_reasons", "rej-ok", "restart không giúp khi lỗi mạng",
            split="live")


# ---------------------------------------------------------------- S51: quét kho đang chạy + lọc lúc tra
def test_s51_store_scan_after_real_ingest_is_clean(persistence_urls, persistence_db):
    r = run_ingest("--fake-embedding", env={"DATABASE_URL_APP": persistence_urls["TEST_DATABASE_URL_APP"]})
    assert r.returncode == 0, r.stdout + r.stderr
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_knowledge_leak.py"), "--db"],
                       capture_output=True, text=True, cwd=ROOT,
                       env={**os.environ, "DATABASE_URL": persistence_urls["TEST_DATABASE_URL"]})
    assert r.returncode == 0 and "db: 250 bản ghi, 0 rò rỉ" in r.stdout, r.stdout + r.stderr


def test_s51_scan_and_search_catch_row_that_bypassed_db(persistence_urls, persistence_db):
    """Superuser gỡ CHECK rồi chèn dòng rò rỉ (trong một giao dịch, rollback sau): quét DB phải bắt được."""
    with psycopg.connect(persistence_urls["TEST_DATABASE_URL_ADMIN"]) as conn:
        conn.execute("ALTER TABLE train_incidents DROP CONSTRAINT train_incidents_no_eval_leak")
        conn.execute("ALTER TABLE train_incidents DROP CONSTRAINT train_incidents_train_case_id")
        conn.execute("INSERT INTO train_incidents (id, content, source, source_split) VALUES (%s, 'x', 't', 'train')",
                     (DEV_ID,))
        leaks = scan_database(conn, load_train_ids(ik.SPLITS))
        conn.rollback()
    assert {leak.record for leak in leaks} == {f"train_incident:{DEV_ID}"}


def test_s51_search_drops_leaking_hits():
    """Lớp cuối: kho trả về một dòng rò rỉ (DB cũ chưa có migration 003) → agent không nhận được nó."""

    class Rows:
        def __init__(self, rows):
            self.rows = rows

        def fetchall(self):
            return self.rows

    class Conn:
        def execute(self, *_):
            return Rows([("train_incident", DEV_ID, "rcaeval:re2-ob", "t", "dấu hiệu", {}, 0.9),
                         ("train_incident", TRAIN_ID, "rcaeval:re1-ob", "t", "dấu hiệu", {}, 0.8),
                         ("runbook", "rb-1#a", "f.md", "t", "có inject_time", {}, 0.7)])

    class FakeDb:
        def transaction(self):
            import contextlib

            return contextlib.nullcontext(Conn())

    hits = vs.KnowledgeStore(FakeDb()).search("dấu hiệu", k=5).hits
    assert [h.id for h in hits] == [TRAIN_ID]
    assert record_leaks("rejection", "r", content=f"như {DEV_ID}")
