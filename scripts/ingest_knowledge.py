"""Nạp runbook (G4-06) và thẻ sự cố tập Train (G4-07) vào kho tri thức RAG (F9). Chạy bằng aiops_app, như migration.

    DATABASE_URL_APP=postgresql://aiops_app:... python scripts/ingest_knowledge.py
    python scripts/ingest_knowledge.py --dry-run            # chỉ đọc + kiểm runbook, không cần DB
    python scripts/ingest_knowledge.py --fake-embedding     # test / CI: embedding giả, không gọi mạng

Quy ước (knowledge/README.md): mỗi mục `##` của runbook là một chunk, citation id `<id>#<mục>`; chunk mang
tiêu đề `#` và đoạn mở đầu của runbook để đọc riêng vẫn hiểu. Metadata lấy từ frontmatter.

Thẻ Train (`knowledge/train_incidents/cards.jsonl`, sinh bằng scripts/build_train_cards.py): mỗi thẻ một dòng,
citation id = case_id. Chỉ nhận case của bộ Train (RE1-OB, RE2-SS); có `eval/splits/rcaeval.json` (máy dev, CI)
thì đối chiếu thêm danh sách train. Image backend không chứa eval/, nên trong init container chỉ kiểm theo bộ.

Chống rò rỉ (G4-09, `src/services/knowledge_guard.py`): mọi chunk (runbook lẫn thẻ) được quét id / nguồn / tiêu đề /
nội dung / metadata trước khi ghi: nhắc mã case ngoài Train hoặc chứa `inject_time` → từ chối cả lô, exit 1, không
ghi gì. DB có cùng luật (migration 003), nên ghi vòng qua script cũng bị chặn.

Idempotent: chunk không đổi nội dung và đã có vector của đúng model thì bỏ qua; runbook bị xoá / đổi mục thì
xoá chunk thừa. Embedding: OpenAI `MODEL_EMBEDDING` (mặc định text-embedding-3-small) khi có OPENAI_API_KEY.
Không có key, hoặc `--non-fatal-embedding` mà gọi API lỗi: vẫn ghi nội dung (tìm theo từ khoá được), vector để
trống và lần chạy sau điền tiếp. Init container `ingest-knowledge` (infra/manifests/aiops/backend.yaml) chạy
script này sau `migrate` ở mỗi lần deploy.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402
from psycopg import sql  # noqa: E402

from src.services.knowledge_catalog import RUNBOOK_SECTIONS  # noqa: E402
from src.services.knowledge_guard import load_train_ids, record_leaks  # noqa: E402
from src.services.vector_store import (  # noqa: E402
    Embedder,
    HashEmbedder,
    content_hash,
    make_embedder,
    vector_literal,
)

RUNBOOK_DIR = ROOT / "knowledge" / "runbooks"
TRAIN_CARDS = ROOT / "knowledge" / "train_incidents" / "cards.jsonl"
SPLITS = ROOT / "eval" / "splits" / "rcaeval.json"
TRAIN_DATASETS = ("re1-ob", "re2-ss")  # Train = toàn bộ RE1-OB + RE2-SS (PRD §7.4)
TABLE_SPLIT = {"runbooks": "runbook", "train_incidents": "train"}  # bảng ingest được → source_split
INGEST_LOCK = 31303
FAULT_TYPES = {"cpu", "mem", "disk", "delay", "loss", "socket", "pod_failure", "code"}
SIGNALS = {"latency", "errors", "traffic", "saturation", "availability"}
ACTIONS = {"rollout_restart", "scale"}
# 5 mục cố định theo thứ tự (knowledge/README.md) → phần sau dấu # của citation id. Dùng chung với API runbook (G4-14).
SECTIONS = RUNBOOK_SECTIONS
REQUIRED_FIELDS = ("id", "title", "fault_type", "signals", "allowed_actions", "sources")


class RunbookError(ValueError):
    pass


@dataclass(frozen=True)
class Chunk:
    id: str
    source: str
    title: str
    content: str
    metadata: dict = field(default_factory=dict)
    embed_text: str = ""  # văn bản đem nhúng; rỗng = cả `content`

    @property
    def embedding_input(self) -> str:
        return self.embed_text or self.content

    @property
    def metadata_json(self) -> str:
        return json.dumps(self.metadata, ensure_ascii=False, sort_keys=True)

    @property
    def hash(self) -> str:
        return content_hash(self.title, self.content + "\x00" + self.embed_text, self.metadata_json)


def card_embed_text(content: str) -> str:
    """Phần đem nhúng của thẻ Train: chỉ dấu hiệu (từ mục '## Dấu hiệu' tới trước '## Kết luận').

    Truy vấn lúc chẩn đoán cũng chỉ có dấu hiệu. Nhúng cả tiêu đề / kết luận (tên loại lỗi) làm embedding ngữ nghĩa
    kéo mọi truy vấn có dòng "CPU: …" về các thẻ có chữ CPU trong tiêu đề: đo LOO bằng text-embedding-3-small,
    fault@1 rơi từ mức đoán mò lên chỉ 0.26 và delay / loss / mem / socket bằng 0 (26/11).
    """
    start, end = content.find("## Dấu hiệu"), content.find("## Kết luận")
    if start < 0 or end <= start:
        raise TrainCardError("thẻ thiếu mục '## Dấu hiệu' hoặc '## Kết luận'")
    return content[start:end].strip()


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def _as_list(value) -> list[str]:
    if value is None:
        return []
    return [str(v) for v in (value if isinstance(value, list) else [value])]


def parse_runbook(path: Path) -> list[Chunk]:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        raise RunbookError(f"{path.name}: thiếu frontmatter YAML")
    meta = yaml.safe_load(m.group(1)) or {}
    body = m.group(2)
    missing = [f for f in REQUIRED_FIELDS if f not in meta]
    if missing:
        raise RunbookError(f"{path.name}: frontmatter thiếu {missing}")
    rb_id = str(meta["id"])
    if rb_id != path.stem:
        raise RunbookError(f"{path.name}: id '{rb_id}' phải trùng tên file")
    faults, signals, actions = (_as_list(meta[k]) for k in ("fault_type", "signals", "allowed_actions"))
    for name, values, allowed in (
        ("fault_type", faults, FAULT_TYPES),
        ("signals", signals, SIGNALS),
        ("allowed_actions", actions, ACTIONS),
    ):
        bad = sorted(set(values) - allowed)
        if bad:
            raise RunbookError(f"{path.name}: {name} không hợp lệ {bad}")

    parts = re.split(r"^## +(.+?)\s*$", body, flags=re.M)
    head, sections = parts[0], list(zip(parts[1::2], parts[2::2], strict=True))
    title_m = re.search(r"^# +(.+?)\s*$", head, re.M)
    title = title_m.group(1) if title_m else str(meta["title"])
    intro = re.sub(r"^# +.+$", "", head, count=1, flags=re.M).strip()
    headings = [h for h, _ in sections]
    if headings != list(SECTIONS):
        raise RunbookError(f"{path.name}: cần đúng 5 mục ## theo thứ tự {list(SECTIONS)}, đang có {headings}")

    source = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.name
    chunks = []
    for heading, content in sections:
        section = SECTIONS[heading]
        chunk_text = f"# {title}\n\n{intro}\n\n## {heading}\n\n{content.strip()}".strip()
        chunks.append(
            Chunk(
                id=f"{rb_id}#{section}",
                source=source,
                title=f"{title} · {heading}",
                content=chunk_text,
                metadata={
                    "runbook_id": rb_id,
                    "section": section,
                    "fault_type": faults,
                    "signals": signals,
                    "allowed_actions": actions,
                },
            )
        )
    return chunks


def load_runbooks(directory: Path = RUNBOOK_DIR) -> list[Chunk]:
    paths = sorted(directory.glob("rb-*.md"))
    if not paths:
        raise RunbookError(f"Không có runbook nào trong {directory}")
    chunks: list[Chunk] = []
    for path in paths:
        chunks.extend(parse_runbook(path))
    ids = [c.id for c in chunks]
    if len(ids) != len(set(ids)):
        raise RunbookError("Trùng citation id giữa các runbook")
    train_ids = load_train_ids(SPLITS)
    leaks = [str(leak) for c in chunks for leak in _chunk_leaks("runbook", c, train_ids)]
    if leaks:
        raise RunbookError("Runbook rò rỉ đề đánh giá: " + "; ".join(leaks[:5]))
    return chunks


def _chunk_leaks(kind: str, chunk: Chunk, train_ids):
    return record_leaks(kind, chunk.id, source=chunk.source, title=chunk.title, content=chunk.content,
                        metadata=chunk.metadata, train_ids=train_ids)


@dataclass
class IngestReport:
    written: int = 0
    embedded: int = 0
    deleted: int = 0
    unchanged: int = 0
    missing_embedding: int = 0
    input_tokens: int = 0
    cost_usd: float = 0.0
    embedding_error: str = ""


class TrainCardError(ValueError):
    pass


def load_train_cards(path: Path = TRAIN_CARDS, splits: Path = SPLITS) -> list[Chunk]:
    """Thẻ Train → Chunk. Từ chối case ngoài Train (luật eval: RAG không chứa case Dev / Test)."""
    if not path.exists():
        return []
    train: set[str] | None = None
    if splits.exists():
        train = set(json.loads(splits.read_text(encoding="utf-8"))["splits"]["train"])
    chunks = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        card = json.loads(line)
        cid = str(card.get("id", ""))
        if not cid.startswith(tuple(f"{d}-" for d in TRAIN_DATASETS)) or card.get("dataset") not in TRAIN_DATASETS:
            raise TrainCardError(f"{path.name}:{n}: '{cid}' không thuộc bộ Train {TRAIN_DATASETS}")
        if train is not None and cid not in train:
            raise TrainCardError(f"{path.name}:{n}: '{cid}' không có trong split train của {splits.name}")
        if "inject_time" in line:
            raise TrainCardError(f"{path.name}:{n}: thẻ không được chứa inject_time")
        meta = {
            k: card[k]
            for k in ("dataset", "system", "service", "fault", "signature", "affected", "version")
            if k in card
        }
        chunks.append(
            Chunk(
                id=cid,
                source=f"rcaeval:{card['dataset']}/{cid}",
                title=card["title"],
                content=card["content"],
                metadata=meta,
                embed_text=card_embed_text(card["content"]),
            )
        )
    ids = [c.id for c in chunks]
    if len(ids) != len(set(ids)):
        raise TrainCardError(f"{path.name}: trùng case_id")
    # Quét cả nội dung / metadata (vd. mục "service khác" hay title nhắc case Dev), không chỉ id.
    leaks = [str(leak) for c in chunks for leak in _chunk_leaks("train_incident", c, train)]
    if leaks:
        raise TrainCardError(f"{path.name}: thẻ ngoài Train / rò rỉ đề đánh giá: " + "; ".join(leaks[:5]))
    return chunks


def ingest_runbooks(
    conn, chunks: list[Chunk], embedder: Embedder | None, *, fatal_embedding: bool = True
) -> IngestReport:
    return ingest_table(conn, "runbooks", chunks, embedder, fatal_embedding=fatal_embedding)


def ingest_train_cards(
    conn, chunks: list[Chunk], embedder: Embedder | None, *, fatal_embedding: bool = True
) -> IngestReport:
    return ingest_table(conn, "train_incidents", chunks, embedder, fatal_embedding=fatal_embedding)


def ingest_table(
    conn, table: str, chunks: list[Chunk], embedder: Embedder | None, *, fatal_embedding: bool = True
) -> IngestReport:
    """Đồng bộ `table` với `chunks` trong transaction của `conn` (aiops_app): thêm / sửa / xoá chunk thừa."""
    split = TABLE_SPLIT[table]
    tbl = sql.Identifier(table)
    report = IngestReport()
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (INGEST_LOCK,))
    existing = {
        r[0]: (r[1], r[2], r[3])
        for r in conn.execute(
            sql.SQL("SELECT id, content_hash, embedding_model, embedding IS NOT NULL FROM {}").format(tbl)
        )
    }
    model = embedder.model if embedder else None
    changed_ids = {c.id for c in chunks if existing.get(c.id, (None,))[0] != c.hash}
    need_vec = [
        c for c in chunks if embedder and (c.id in changed_ids or not existing[c.id][2] or existing[c.id][1] != model)
    ]
    vectors: dict[str, str] = {}
    if need_vec:
        try:
            batch = embedder.embed([c.embedding_input for c in need_vec])
            vectors = {c.id: vector_literal(v) for c, v in zip(need_vec, batch.vectors, strict=True)}
            report.input_tokens, report.cost_usd = batch.input_tokens, batch.cost_usd
        except Exception as exc:
            if fatal_embedding:
                raise
            report.embedding_error = type(exc).__name__

    upsert = sql.SQL(
        "INSERT INTO {} (id, source, source_split, title, content, metadata, content_hash, "
        "embedding, embedding_model, updated_at) "
        "VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s::vector, %s, now()) "
        "ON CONFLICT (id) DO UPDATE SET source = EXCLUDED.source, title = EXCLUDED.title, "
        "content = EXCLUDED.content, metadata = EXCLUDED.metadata, content_hash = EXCLUDED.content_hash, "
        "embedding = EXCLUDED.embedding, embedding_model = EXCLUDED.embedding_model, updated_at = now()"
    ).format(tbl)
    set_vec = sql.SQL("UPDATE {} SET embedding = %s::vector, embedding_model = %s, updated_at = now() WHERE id = %s")
    for c in chunks:
        vec = vectors.get(c.id)
        if c.id in changed_ids:
            conn.execute(
                upsert,
                (c.id, c.source, split, c.title, c.content, c.metadata_json, c.hash, vec, model if vec else None),
            )
            report.written += 1
        elif vec:
            conn.execute(set_vec.format(tbl), (vec, model, c.id))
        else:
            report.unchanged += 1
        if vec:
            report.embedded += 1

    keep = [c.id for c in chunks]
    report.deleted = conn.execute(sql.SQL("DELETE FROM {} WHERE NOT (id = ANY(%s))").format(tbl), (keep,)).rowcount
    report.missing_embedding = (
        conn.execute(
            sql.SQL("SELECT count(*) FROM {} WHERE embedding IS NULL OR embedding_model IS DISTINCT FROM %s").format(
                tbl
            ),
            (model,),
        ).fetchone()[0]
        if model
        else len(chunks)
    )
    return report


def _summary(name: str, n: int, r: IngestReport) -> str:
    return (
        f"{name}: {n} chunk, ghi {r.written}, nhúng {r.embedded}, xoá {r.deleted}, "
        f"không đổi {r.unchanged}, thiếu vector {r.missing_embedding}; {r.input_tokens} token, {r.cost_usd:.6f} USD"
        + (f"; embedding lỗi ({r.embedding_error}), lần sau điền tiếp" if r.embedding_error else "")
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", type=Path, default=RUNBOOK_DIR, help="thư mục runbook (mặc định knowledge/runbooks)")
    parser.add_argument(
        "--train-cards", type=Path, default=TRAIN_CARDS, help="file thẻ Train (jsonl); không có thì bỏ qua"
    )
    parser.add_argument("--dry-run", action="store_true", help="chỉ đọc và kiểm runbook, không ghi DB")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--fake-embedding", action="store_true", help="embedding giả tất định (test / CI)")
    group.add_argument("--no-embedding", action="store_true", help="chỉ ghi nội dung, tìm theo từ khoá")
    parser.add_argument(
        "--non-fatal-embedding",
        action="store_true",
        help="gọi embedding lỗi thì vẫn ghi nội dung và thoát 0 (init container: không chặn deploy)",
    )
    args = parser.parse_args(argv)

    try:
        chunks = load_runbooks(args.dir)
        cards = load_train_cards(args.train_cards)
    except (RunbookError, TrainCardError) as exc:
        print(f"Dữ liệu tri thức không hợp lệ: {exc}", file=sys.stderr)
        return 1
    if args.dry_run:
        print(
            f"OK: {len(chunks)} chunk từ {len({c.metadata['runbook_id'] for c in chunks})} runbook, "
            f"{len(cards)} thẻ sự cố Train"
        )
        return 0

    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    url = os.environ.get("DATABASE_URL_APP", "")
    if not url:
        print("Đặt DATABASE_URL_APP (role aiops_app)", file=sys.stderr)
        return 2
    if args.fake_embedding:
        embedder: Embedder | None = HashEmbedder()
    elif args.no_embedding:
        embedder = None
    else:
        from src.config import Settings

        embedder = make_embedder(Settings())
        if embedder is None:
            print("Không có OPENAI_API_KEY: chỉ ghi nội dung, RAG tìm theo từ khoá", file=sys.stderr)

    from scripts.migrate_db import connect
    from src.services import llm_usage
    from src.services.db import close_pools, get_database

    try:
        # Sổ chi phí (G5-02): lượt embedding của lần nạp ghi component ingest vào chính DB đang nạp.
        with llm_usage.use_ledger(llm_usage.PostgresLedger(get_database(url))), llm_usage.usage_scope("ingest"), \
                connect(url) as conn:
            if conn.execute("SELECT current_user").fetchone()[0] != "aiops_app":
                print("Ingest cần role aiops_app (DATABASE_URL_APP)", file=sys.stderr)
                return 2
            fatal = not args.non_fatal_embedding
            report = ingest_runbooks(conn, chunks, embedder, fatal_embedding=fatal)
            train_report = ingest_train_cards(conn, cards, embedder, fatal_embedding=fatal)
    except Exception as exc:
        # Không in URL / mật khẩu.
        print(f"Ingest lỗi ({type(exc).__name__})", file=sys.stderr)
        return 1
    finally:
        close_pools()
    print(_summary("runbooks", len(chunks), report))
    print(_summary("train_incidents", len(cards), train_report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
