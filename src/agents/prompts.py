"""Prompt loader: `load_prompt(name)` đọc file `.md` từ `prompts/` (cache `@lru_cache`), `render_app_context()` điền
kiến thức app profile vào prompt RCA."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

_PROMPTS_DIR = Path(__file__).resolve().parent.parent.parent / "prompts"

def render_app_context(text: str) -> str:
    """Điền kiến thức của app profile (G4-20) vào prompt RCA: `{{app_description}}` và `{{telemetry_notes}}`.

    `{{telemetry_notes}}` đứng riêng một dòng; profile không có ghi chú (generic) thì bỏ cả dòng đó.
    """
    from src.app_profile import get_profile

    profile = get_profile()
    out = text.replace("{{app_description}}", profile.describe_app())
    notes = profile.telemetry_notes
    return out.replace("{{telemetry_notes}}\n", notes + "\n" if notes else "").replace("{{telemetry_notes}}", notes)


def has_changes(ds) -> bool:
    """Datasource có sổ thay đổi (khả năng tùy chọn `changes`, G5-26.2: chỉ live)."""
    return ds is not None and getattr(ds, "changes", None) is not None


def render_changes_rule(text: str, enabled: bool) -> str:
    """`{{changes_rule}}` đứng riêng một dòng: có sổ thay đổi thì thay bằng `prompts/rca_changes_rule.md`, không thì bỏ
    cả dòng (replay: prompt giữ nguyên như trước G5-26.2)."""
    rule = load_prompt("rca_changes_rule.md").strip() if enabled else ""
    return text.replace("{{changes_rule}}\n", rule + "\n" if rule else "").replace("{{changes_rule}}", rule)


def render_memory_rule(text: str, enabled: bool) -> str:
    """`{{memory_rule}}` đứng riêng một dòng: có post-mortem khớp trong memory live (G5-29.1) thì thay bằng
    `prompts/rca_memory_rule.md`, không thì bỏ cả dòng (replay không tra memory live: prompt giữ nguyên như trước)."""
    rule = load_prompt("rca_memory_rule.md").strip() if enabled else ""
    return text.replace("{{memory_rule}}\n", rule + "\n" if rule else "").replace("{{memory_rule}}", rule)


@lru_cache(maxsize=16)
def load_prompt(name: str) -> str:
    """Đọc prompt file, cache kết quả. Raise FileNotFoundError nếu thiếu."""
    path = _PROMPTS_DIR / name
    if not path.exists():
        raise FileNotFoundError(f"Prompt file không tồn tại: {path}")
    return path.read_text(encoding="utf-8")

