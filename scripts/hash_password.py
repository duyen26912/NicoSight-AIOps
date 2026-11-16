"""Sinh hash argon2 cho mật khẩu tài khoản cố định (MVP-05).

    python scripts/hash_password.py            # hỏi mật khẩu (không hiện trên màn hình)
    python scripts/hash_password.py sre1       # in sẵn dòng AUTH_SRE1_PASSWORD_HASH=...

Dán kết quả vào `.env` (hoặc Secret khi deploy). Không commit mật khẩu hay hash thật.
"""

from __future__ import annotations

import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.services.auth import ACCOUNTS, hash_password  # noqa: E402


def main(argv: list[str]) -> int:
    username = argv[0] if argv else ""
    if username and username not in ACCOUNTS:
        print(f"Không có tài khoản {username!r}. Có: {', '.join(ACCOUNTS)}", file=sys.stderr)
        return 2
    password = getpass.getpass("Mật khẩu: ")
    if len(password) < 8:
        print("Mật khẩu cần ít nhất 8 ký tự", file=sys.stderr)
        return 2
    if getpass.getpass("Nhập lại: ") != password:
        print("Hai lần nhập không khớp", file=sys.stderr)
        return 2
    hashed = hash_password(password)
    print(f"AUTH_{username.upper()}_PASSWORD_HASH={hashed}" if username else hashed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
