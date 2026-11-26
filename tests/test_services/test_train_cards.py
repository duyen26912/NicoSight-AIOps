"""G4-07: thẻ sự cố tập Train (scripts/build_train_cards.py → knowledge/train_incidents/cards.jsonl → train_incidents).

Phần sinh thẻ dùng case RCAEval TỔNG HỢP (tests/fixtures/rcaeval_case.py), không cần dữ liệu thật. Phần cuối kiểm
file thẻ đã commit (chỉ case Train, không inject_time) và nạp vào Postgres thật.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from eval.bench import rag_train_loo as loo
from scripts import build_train_cards as btc
from scripts import ingest_knowledge as ik
from src.datasources.base import MetricSeries, Sample
from src.evidence import signature as sig
from src.services import vector_store as vs
from tests.fixtures.rcaeval_case import CASE_ID, make_case

SPLITS = json.loads(ik.SPLITS.read_text(encoding="utf-8"))["splits"]


# ---------------------------------------------------------------- sinh thẻ


def _series(values: list[float], signal: str = "cpu", service: str = "s") -> MetricSeries:
    t0 = datetime(2026, 1, 1, tzinfo=UTC)
    return MetricSeries(service, signal, [Sample(t0 + timedelta(seconds=i), v) for i, v in enumerate(values)])


def test_deviation_sign_and_description():
    t_a = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=10)
    up, down, flat = sig.deviations(
        [
            _series([1.0, 1.1, 0.9, 1.0, 1.05, 1.0, 0.95, 1.0, 1.1, 1.0] + [5.0] * 5),
            _series([10.0, 10.5, 9.5, 10.0, 10.2, 9.8, 10.1, 9.9, 10.0, 10.3] + [0.0] * 5, "socket"),
            _series([1.0, 1.1, 0.9, 1.0, 1.05, 1.0, 0.95, 1.0, 1.1, 1.0] + [1.0] * 5, "memory_bytes"),
        ],
        t_a,
    )
    assert up.z > sig.Z_STRONG and down.z < -sig.Z_WEAK and abs(flat.z) < sig.Z_WEAK
    assert sig.describe(up).startswith("CPU: tăng rất mạnh (z=+")
    assert sig.describe(down).startswith("socket: giảm")
    assert sig.describe(flat) == "memory: bình thường"
    assert sig.deviations([_series([1.0, 2.0])], t_a) == []  # thiếu đoạn nền


def test_build_card_from_synthetic_case(tmp_path, monkeypatch):
    make_case(tmp_path)  # lỗi cpu ở cartservice từ alert_time; latency cart + checkout tăng
    monkeypatch.setitem(btc.TRAIN_DATASETS, "re2-ob", "Online Boutique (test)")
    card = btc.build_card(
        CASE_ID, {"case_id": CASE_ID, "dataset": "re2-ob", "service": "cartservice", "fault": "cpu"}, tmp_path / "blind"
    )
    assert card["id"] == CASE_ID and card["service"] == "cartservice" and card["fault"] == "cpu"
    assert card["signature"]["cpu"] > sig.Z_STRONG
    assert card["signature"]["latency_p99_seconds"] > sig.Z_STRONG
    assert abs(card["signature"]["memory_bytes"]) < sig.Z_WEAK
    assert {a["service"] for a in card["affected"]} == {"checkoutservice"}
    text = card["content"]
    assert "## Dấu hiệu ở service gốc" in text and "- CPU: tăng rất mạnh" in text and "- memory: bình thường" in text
    assert text.rstrip().endswith("Root cause: cartservice. Loại lỗi: cpu (CPU tăng cao (CPU hog / saturation)).")
    assert "inject_time" not in json.dumps(card)
    # Truy vấn LOO không lộ đáp án.
    query = loo.signature_query(text)
    assert "Root cause" not in query and "cartservice" not in query


def test_build_card_rejects_non_train_dataset(tmp_path):
    make_case(tmp_path)
    with pytest.raises(ValueError, match="không thuộc Train"):
        btc.build_card(
            CASE_ID,
            {"case_id": CASE_ID, "dataset": "re2-ob", "service": "cartservice", "fault": "cpu"},
            tmp_path / "blind",
        )


# ---------------------------------------------------------------- nạp thẻ (chặn rò rỉ)


def _card(cid: str, fault: str = "cpu", dataset: str | None = None, extra: str = "") -> dict:
    dataset = dataset or cid.rsplit("-", 1)[0]
    content = (
        f"# Sự cố tập Train {cid}\n\n## Dấu hiệu ở service gốc\n- CPU: tăng rất mạnh{extra}\n\n"
        f"## Service khác bị lệch mạnh nhất\n- không service nào lệch rõ\n\n## Kết luận\nLoại lỗi: {fault}."
    )
    return {
        "id": cid,
        "dataset": dataset,
        "system": "x",
        "service": "svc",
        "fault": fault,
        "title": cid,
        "content": content,
        "signature": {"cpu": 20.0},
        "affected": [],
        "version": 1,
    }


def _write_cards(path, cards):
    path.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cards), encoding="utf-8")
    return path


def test_load_train_cards_accepts_train_only(tmp_path):
    train_ids = SPLITS["train"][:2]
    chunks = ik.load_train_cards(_write_cards(tmp_path / "c.jsonl", [_card(c) for c in train_ids]))
    assert [c.id for c in chunks] == train_ids
    assert chunks[0].source == f"rcaeval:{chunks[0].metadata['dataset']}/{train_ids[0]}"
    assert ik.load_train_cards(tmp_path / "missing.jsonl") == []


@pytest.mark.parametrize("split", ["dev", "test", "generalization"])
def test_load_train_cards_rejects_eval_cases(tmp_path, split):
    bad = SPLITS[split][0]
    with pytest.raises(ik.TrainCardError, match="Train"):
        ik.load_train_cards(_write_cards(tmp_path / "c.jsonl", [_card(SPLITS["train"][0]), _card(bad)]))


def test_load_train_cards_rejects_unknown_id_inject_time_and_duplicates(tmp_path):
    with pytest.raises(ik.TrainCardError, match="split train"):
        ik.load_train_cards(_write_cards(tmp_path / "a.jsonl", [_card("re1-ob-9999")]))
    with pytest.raises(ik.TrainCardError, match="inject_time"):
        ik.load_train_cards(_write_cards(tmp_path / "b.jsonl", [_card(SPLITS["train"][0], extra=" inject_time")]))
    with pytest.raises(ik.TrainCardError, match="trùng"):
        ik.load_train_cards(_write_cards(tmp_path / "c.jsonl", [_card(SPLITS["train"][0])] * 2))
    # Không có file split (image backend): vẫn chặn theo bộ.
    with pytest.raises(ik.TrainCardError, match="Train"):
        ik.load_train_cards(_write_cards(tmp_path / "d.jsonl", [_card(SPLITS["dev"][0])]), splits=tmp_path / "none")


def test_loo_retrieves_same_fault_on_separable_cards():
    cards = [_card(f"re1-ob-{i:04d}", "cpu") for i in range(3)] + [
        {**_card(f"re1-ob-{i:04d}", "mem"), "content": _card("x", "mem")["content"].replace("CPU", "memory")}
        for i in range(3, 6)
    ]
    result = loo.loo(cards, vs.HashEmbedder(), k=2)
    assert result["summary"]["all"]["fault_at_1"] == 1.0
    assert result["summary"]["all"]["baseline_majority"] == 0.5


# ---------------------------------------------------------------- file thẻ đã commit


@pytest.mark.skipif(not ik.TRAIN_CARDS.exists(), reason="chưa sinh knowledge/train_incidents/cards.jsonl")
def test_committed_cards_cover_train_split_only():
    chunks = ik.load_train_cards()  # tự kiểm: chỉ Train, không inject_time, không trùng
    assert sorted(c.id for c in chunks) == sorted(SPLITS["train"])
    evaluation = set(SPLITS["dev"]) | set(SPLITS["test"]) | set(SPLITS["generalization"])
    text = ik.TRAIN_CARDS.read_text(encoding="utf-8")
    assert not [cid for cid in evaluation if cid in text]
    assert {c.metadata["fault"] for c in chunks} <= ik.FAULT_TYPES


# ---------------------------------------------------------------- Postgres thật


def test_card_embed_text_excludes_answer():
    text = ik.card_embed_text(_card(SPLITS["train"][0], "mem")["content"])
    assert text.startswith("## Dấu hiệu") and "Kết luận" not in text and "mem" not in text
    with pytest.raises(ik.TrainCardError, match="Dấu hiệu"):
        ik.card_embed_text("# chỉ có tiêu đề")


def test_ingest_train_cards_and_search(persistence_urls, persistence_db, tmp_path):
    ids = SPLITS["train"][:3]
    cards = [
        _card(ids[0], "cpu"),
        _card(ids[1], "cpu"),
        {**_card(ids[2], "mem"), "content": _card(ids[2], "mem")["content"].replace("CPU", "memory")},
    ]
    chunks = ik.load_train_cards(_write_cards(tmp_path / "c.jsonl", cards))
    with psycopg.connect(persistence_urls["TEST_DATABASE_URL_APP"]) as conn:
        report = ik.ingest_train_cards(conn, chunks, vs.HashEmbedder())
        assert (report.written, report.embedded) == (3, 3)
        conn.commit()
        assert ik.ingest_train_cards(conn, chunks[:2], vs.HashEmbedder()).deleted == 1
        assert conn.execute("SELECT DISTINCT source_split FROM train_incidents").fetchall() == [("train",)]
    hits = (
        vs.KnowledgeStore(persistence_db, vs.HashEmbedder())
        .search("CPU tăng rất mạnh", sources=["train_incident"])
        .hits
    )
    assert hits and hits[0].kind == "train_incident" and hits[0].metadata["fault"] == "cpu"
