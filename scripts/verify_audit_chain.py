"""Kiểm tra hash chain của audit log Postgres / JSONL (G3-13, PRD F6).

    python scripts/verify_audit_chain.py --db                # đọc DATABASE_URL trong .env
    python scripts/verify_audit_chain.py                     # ưu tiên DB, rồi AUDIT_LOG_PATH
    python scripts/verify_audit_chain.py data/audit.jsonl

Exit code: 0 chuỗi đúng · 1 chuỗi đứt (in id bản ghi đầu tiên sai) · 2 không đọc được nguồn.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import get_settings  # noqa: E402
from src.hitl.audit import load_records  # noqa: E402
from src.models.audit import verify_chain  # noqa: E402
from src.services.db import AuditRepository, Database  # noqa: E402


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):  # console Windows (cp1252) không in được tiếng Việt
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", help="JSONL file (overrides DATABASE_URL)")
    parser.add_argument("--db", action="store_true", help="Read DATABASE_URL from environment/.env")
    args = parser.parse_args(argv)
    settings = get_settings()
    if args.db and args.path:
        parser.error("--db cannot be combined with a JSONL path")
    use_db = args.db or (args.path is None and bool(settings.database_url))
    path = Path(args.path or settings.audit_log_path or "data/audit.jsonl")
    source = "PostgreSQL audit_log" if use_db else str(path)
    try:
        if use_db:
            if not settings.database_url:
                print("DATABASE_URL is required for --db", file=sys.stderr)
                return 2
            database = Database(settings.database_url)
            try:
                records = AuditRepository(database).records()
            finally:
                database.close()
        else:
            records = load_records(path)
    except (psycopg.Error, TimeoutError) as exc:
        print(f"Cannot read audit DB ({type(exc).__name__})", file=sys.stderr)
        return 2
    except FileNotFoundError:
        print(f"Không thấy file audit: {path}", file=sys.stderr)
        return 2
    except ValueError as e:  # dòng không parse được = file bị sửa sai định dạng
        print(f"File audit hỏng định dạng: {e}", file=sys.stderr)
        return 1
    ids = [r.id for r in records]
    if ids != list(range(1, len(ids) + 1)):
        gap = next((i + 1 for i, rid in enumerate(ids) if rid != i + 1), len(ids) + 1)
        print(f"ĐỨT CHUỖI: id không liên tục (mất / chèn bản ghi) tại vị trí id={gap}")
        return 1
    broken = verify_chain(records)
    if broken is not None:
        print(f"ĐỨT CHUỖI: bản ghi id={broken} bị sửa (hoặc mọi bản ghi sau nó)")
        return 1
    print(f"OK: {len(records)} bản ghi, hash chain nguyên vẹn ({source})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
