"""G4-12: prompt `prompts/rca_react.md` của investigator ReAct.

Prompt là file ngoài với `{{placeholder}}`; render xong không còn placeholder; hướng agent tới dấu hiệu PHÂN BIỆT của
từng loại lỗi và tool `search_knowledge` (G4-08); không nêu tên service học từ Dev trong phần hướng dẫn.
"""

from __future__ import annotations

import re
from typing import get_args

import pytest

from src.agents.prompts import load_prompt
from src.agents.react_investigator import render_system_prompt
from src.agents.tools.observability import TOOLS
from src.models.rca import FaultType

FAULT_TYPES = get_args(FaultType)

_SERVICE_NAME = re.compile(r"\b(?:[a-z]+service|frontend|redis-cart|loadgenerator)\b")
_TOOL_REF = re.compile(r"`(get_[a-z_]+|search_[a-z_]+)`")


def _section(text: str, title: str) -> str:
    start = text.index(f"## {title}")
    nxt = text.find("\n## ", start + 3)
    return text[start: nxt if nxt != -1 else len(text)]


@pytest.mark.parametrize("protocol", ["json", "native"])
def test_render_fills_every_placeholder(protocol):
    out = render_system_prompt(protocol, max_iterations=7, max_calls_per_round=3)
    assert not re.findall(r"\{\{\s*\w+\s*\}\}", out)  # ví dụ JSON của giao thức có "}}" thật, không phải placeholder
    assert "tối đa 7 lượt" in out and "tối đa 3 tool" in out
    for name in TOOLS:  # catalog tool đầy đủ, cùng một nguồn với allowlist
        assert f"`{name}(" in out


def test_raw_prompt_uses_placeholders_not_hardcoded_limits():
    raw = load_prompt("rca_react.md")
    for ph in ("{{tools}}", "{{protocol}}", "{{max_iterations}}"):
        assert ph in raw


def test_fault_section_covers_distinguishing_signals_for_each_fault():
    sec = _section(load_prompt("rca_react.md"), "Tách loại lỗi")
    for fault in ("cpu", "mem", "disk", "delay", "loss", "socket"):
        assert f"- `{fault}`:" in sec, fault
    assert "Chống" in sec and "search_knowledge" in sec
    assert '"train_incident"' in sec and '"runbook"' in sec


def test_fault_section_lists_every_fault_type_of_the_schema():
    sec = _section(load_prompt("rca_react.md"), "Tách loại lỗi")
    assert {f for f in FAULT_TYPES if f"- `{f}`:" in sec} == set(FAULT_TYPES)


def test_prompt_only_names_tools_that_exist():
    raw = load_prompt("rca_react.md")
    named = set(_TOOL_REF.findall(raw))
    assert named and named <= set(TOOLS), named - set(TOOLS)
    assert "search_runbook" not in raw


@pytest.mark.parametrize("title", ["Cách làm việc", "Tách loại lỗi", "Dùng tri thức tham khảo"])
def test_guidance_sections_name_no_service(title):
    """Luật eval: không nêu tên service học từ Dev. Phần hướng dẫn chung không được nêu tên service nào."""
    assert not _SERVICE_NAME.findall(_section(load_prompt("rca_react.md"), title))
