"""CHANGELOG phải có ghi chú hợp lệ cho mọi tag phát hành."""

import os
import re
import subprocess

import pytest

from src.changelog import CHANGELOG_PATH, VERSION_PATTERN, load_changelog, parse_changelog, release_notes


def test_changelog_covers_release_tags():
    source = CHANGELOG_PATH.read_text(encoding="utf-8")
    entries = parse_changelog(source)
    try:
        result = subprocess.run(
            ["git", "tag", "--list", "v*"], cwd=CHANGELOG_PATH.parent, capture_output=True, text=True, check=True,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        if os.environ.get("CI") == "true":
            raise
        pytest.skip("Không có Git metadata trong container devbox")
    release_tags = {tag for tag in result.stdout.splitlines() if re.fullmatch(VERSION_PATTERN, tag)}
    assert "v0.1.0" in release_tags, "Phải fetch tag phát hành trước khi kiểm CHANGELOG"
    assert not release_tags.difference(entry.version for entry in entries)
    for tag in release_tags:
        notes = release_notes(source, tag)
        assert notes.startswith(("### Thêm", "### Thay đổi", "### Sửa lỗi", "### An toàn"))


def test_release_notes_only_extract_requested_version():
    source = (
        "## [Chưa phát hành]\n\nMục sắp ra\n\n"
        "## [v2.0.0] – 01/12/2026\n\n### Thêm\n\n- Bản mới\n\n"
        "## [v1.0.0] – 30/11/2026\n\n- Bản cũ\n"
    )
    assert release_notes(source, "v2.0.0") == "### Thêm\n\n- Bản mới"
    with pytest.raises(ValueError, match=r"thiếu ghi chú cho \[v3\.0\.0\]"):
        release_notes(source, "v3.0.0")
    with pytest.raises(ValueError, match="sai định dạng"):
        parse_changelog(source.replace(" – 01/12/2026", ""))


def test_missing_changelog(tmp_path):
    assert load_changelog(tmp_path / "CHANGELOG.md") == ()
