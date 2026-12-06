"""G6-11: trợ lý chat biết mức SEV0–SEV3 (PRD 8.3): bảng trong prompt, mã SEV trong output tool, lọc theo mã SEV."""

from __future__ import annotations

from src.agents.nodes.runtime import render_severity_table
from src.models.incident import SEVERITY_MEANING, SEVERITY_SEV, sev_label
from tests.test_agents.test_chat_telemetry import World
from tests.test_eval_live_regress_severity import _alert_rules


def test_severity_table_covers_every_level():
    assert set(SEVERITY_MEANING) == set(SEVERITY_SEV)
    table = render_severity_table()
    for sev, code in SEVERITY_SEV.items():
        assert f"| {code} | `{sev}` |" in table
    assert "Người dùng thấy lỗi trên site" in table


def test_meaning_lists_rules_at_their_level():
    """Mỗi rule của nhóm được nhắc đúng ở mức của nó (ServiceLatencyP99High có ở cả SEV1 và SEV2)."""
    for r in _alert_rules():
        assert r["alert"] in SEVERITY_MEANING[r["labels"]["severity"]][1], r["alert"]


def test_chat_system_prompt_has_severity_table():
    from src.agents.nodes.runtime import ChatRuntime

    prompt = ChatRuntime().system_prompt(4)
    assert "{{" not in prompt
    assert "## Mức độ SEV0–SEV3" in prompt and "| SEV0 | `critical` |" in prompt


def test_tools_show_sev_code_and_filter_by_it():
    w = World()
    inc = w.alert("k1").incident.id
    assert sev_label("critical") == "SEV0 (critical)" and sev_label("bogus") == "bogus"
    listed = w.run("list_incidents", severity="SEV0").content
    assert inc in listed and "SEV0 (critical)" in listed
    assert "Không có incident" in w.run("list_incidents", severity="SEV2").content
    assert "mức SEV0 (critical)" in w.run("get_incident", incident_id=inc).content
    assert "SEV0 (critical)" in w.run("list_active_alerts").content
