"""Đọc cùng một changelog cho API và ghi chú GitHub Release."""

from __future__ import annotations

import argparse
import logging
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path

CHANGELOG_PATH = Path(__file__).resolve().parents[1] / "CHANGELOG.md"
UNRELEASED = "Chưa phát hành"
VERSION_PATTERN = r"v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
RELEASE_HEADING = re.compile(rf"## \[({VERSION_PATTERN})\] – (\d{{2}}/\d{{2}}/\d{{4}})")
SECTION_HEADING = re.compile(r"^## .+$", re.MULTILINE)
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChangelogEntry:
    version: str
    date: str | None
    markdown: str


def parse_changelog(source: str) -> tuple[ChangelogEntry, ...]:
    entries: dict[str, ChangelogEntry] = {}
    headings = list(SECTION_HEADING.finditer(source))
    for index, heading in enumerate(headings):
        title = heading[0].rstrip()
        match = RELEASE_HEADING.fullmatch(title)
        if title == f"## [{UNRELEASED}]" and index == 0:
            version, date = UNRELEASED, None
        elif match:
            version = match[1]
            date = datetime.strptime(match[2], "%d/%m/%Y").date().isoformat()
        else:
            raise ValueError(f"Tiêu đề CHANGELOG sai định dạng: {title}")
        if version in entries:
            raise ValueError(f"CHANGELOG có hai mục [{version}]")
        end = headings[index + 1].start() if index + 1 < len(headings) else len(source)
        entries[version] = ChangelogEntry(version, date, source[heading.end():end].strip())
    if UNRELEASED not in entries:
        raise ValueError(f"CHANGELOG thiếu mục [{UNRELEASED}] ở đầu")
    return tuple(entries.values())


@lru_cache(maxsize=1)
def load_changelog(path: Path = CHANGELOG_PATH) -> tuple[ChangelogEntry, ...]:
    try:
        return parse_changelog(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logger.warning("Không đọc được changelog: %s", exc)
        return ()


def release_notes(source: str, version: str) -> str:
    for entry in parse_changelog(source):
        if entry.version == version and entry.date and entry.markdown:
            return entry.markdown
    raise ValueError(
        f"CHANGELOG.md thiếu ghi chú cho [{version}]. "
        f"Chuyển các mục từ [{UNRELEASED}] vào bản mới trong PR release."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Trích nội dung một bản release từ CHANGELOG.md (stdin).")
    parser.add_argument("version")
    args = parser.parse_args()
    try:
        print(release_notes(sys.stdin.read(), args.version))
    except ValueError as exc:
        parser.exit(1, f"{exc}\n")
