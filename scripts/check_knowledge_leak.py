"""Quét kho tri thức RAG tìm rò rỉ đề đánh giá (G4-09): case Dev / Test / Generalization, `inject_time`.

    python scripts/check_knowledge_leak.py                  # quét file sẽ ingest (knowledge/runbooks, thẻ Train)
    DATABASE_URL=... python scripts/check_knowledge_leak.py --db   # quét thêm 3 bảng trong DB (role nào có SELECT)

Luật ở `src/services/knowledge_guard.py`. Có `eval/splits/rcaeval.json` thì đối chiếu thêm split train.
Exit 0 = sạch; 1 = có rò rỉ (in từng bản ghi); 2 = không đọc được nguồn. Không in URL / mật khẩu DB.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.ingest_knowledge import RUNBOOK_DIR, SPLITS, TRAIN_CARDS, parse_runbook  # noqa: E402
from src.services.knowledge_guard import load_train_ids, scan, scan_database  # noqa: E402


def file_records(runbooks: Path = RUNBOOK_DIR, cards: Path = TRAIN_CARDS) -> list[dict]:
    """Bản ghi như sẽ vào DB. Đọc thẳng file (không qua loader của ingest, vì loader đã từ chối rò rỉ)."""
    records = [
        {"kind": "runbook", "id": c.id, "source": c.source, "title": c.title, "content": c.content, "metadata": c.metadata}
        for path in sorted(runbooks.glob("rb-*.md"))
        for c in parse_runbook(path)
    ]
    if cards.exists():
        for line in cards.read_text(encoding="utf-8").splitlines():
            if line.strip():
                card = json.loads(line)
                meta = {k: v for k, v in card.items() if k not in ("id", "title", "content")}
                records.append({"kind": "train_incident", "id": str(card.get("id", "")), "source": "",
                                "title": card.get("title", ""), "content": card.get("content", ""), "metadata": meta})
    return records


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runbooks", type=Path, default=RUNBOOK_DIR)
    ap.add_argument("--train-cards", type=Path, default=TRAIN_CARDS)
    ap.add_argument("--db", action="store_true", help="quét thêm bảng runbooks / train_incidents / rejection_reasons")
    args = ap.parse_args(argv)
    train_ids = load_train_ids(SPLITS)
    try:
        records = file_records(args.runbooks, args.train_cards)
    except Exception as exc:  # noqa: BLE001
        print(f"Không đọc được file tri thức: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    leaks = scan(records, train_ids)
    print(f"file: {len(records)} bản ghi, {len(leaks)} rò rỉ")
    if args.db:
        url = os.environ.get("DATABASE_URL", "")
        if not url:
            print("--db cần DATABASE_URL", file=sys.stderr)
            return 2
        from scripts.migrate_db import connect

        try:
            with connect(url) as conn:
                db_leaks = scan_database(conn, train_ids)
                n = sum(conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]  # noqa: S608
                        for t in ("runbooks", "train_incidents", "rejection_reasons"))
        except Exception as exc:  # noqa: BLE001
            print(f"Không đọc được DB ({type(exc).__name__})", file=sys.stderr)
            return 2
        print(f"db: {n} bản ghi, {len(db_leaks)} rò rỉ")
        leaks += db_leaks
    for leak in leaks:
        print(f"RÒ RỈ {leak}")
    return 1 if leaks else 0


if __name__ == "__main__":
    raise SystemExit(main())
