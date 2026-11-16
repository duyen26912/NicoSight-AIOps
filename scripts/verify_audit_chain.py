"""Kiểm tra hash chain của audit log JSONL (MVP-06, PRD F6); exit 1 nếu có bản ghi bị sửa / xoá / chèn.

    python scripts/verify_audit_chain.py                     # đọc AUDIT_LOG_PATH trong .env
    python scripts/verify_audit_chain.py data/audit.jsonl

Exit code: 0 chuỗi đúng · 1 chuỗi đứt (in id bản ghi đầu tiên sai) · 2 không đọc được file.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import get_settings  # noqa: E402
from src.hitl.audit import load_records  # noqa: E402
from src.models.audit import verify_chain  # noqa: E402


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):  # console Windows (cp1252) không in được tiếng Việt
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    path = Path(argv[0] if argv else get_settings().audit_log_path or "data/audit.jsonl")
    try:
        records = load_records(path)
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
    print(f"OK: {len(records)} bản ghi, hash chain nguyên vẹn ({path})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
