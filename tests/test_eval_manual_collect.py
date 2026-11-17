"""MVP-13: eval/manual/collect.py chấm đúng case từ snapshot API (dữ liệu dựng bằng model thật của backend)."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from src.models.chaos import CHAOS_SCENARIOS
from src.models.incident import Alert, IncidentDetail, TimelineEvent
from src.models.proposal import Proposal
from src.models.rca import Evidence, RCAResult, Suspect

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("manual_collect", ROOT / "eval" / "manual" / "collect.py")
collect = importlib.util.module_from_spec(_spec)
sys.modules["manual_collect"] = collect  # dataclass cần module đã đăng ký
_spec.loader.exec_module(collect)

T0 = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)


def _iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def _case(cid="M1", scenario="payment-memory-leak", service="paymentservice", fault="mem", **kw) -> dict:
    return {"id": cid, "kind": "chaos", "scenario": scenario, "expect": {"service": service, "fault_type": fault}, **kw}


def _inject(rid: int, at: datetime, scenario="payment-memory-leak", chaos_id="ch_aaaa1111", actor="sre1") -> dict:
    return {
        "id": rid,
        "at": _iso(at),
        "actor": actor,
        "action": "chaos.inject",
        "target": scenario,
        "outcome": "ok",
        "detail": {"chaos_id": chaos_id},
        "prev_hash": "0" * 64,
        "hash": "1" * 64,
    }


def _blocked(rid: int, actor: str, code: str, target="p_1", action="proposal.approve", outcome="blocked") -> dict:
    return {
        "id": rid,
        "at": _iso(T0 + timedelta(minutes=5)),
        "actor": actor,
        "action": action,
        "target": target,
        "outcome": outcome,
        "detail": {"code": code, "message": "chặn"} if outcome == "blocked" else {},
        "prev_hash": "0" * 64,
        "hash": "1" * 64,
    }


def _incident(
    opened: datetime,
    services=("paymentservice",),
    root="paymentservice",
    fault="mem",
    rca=True,
    proposal_status="executed",
) -> dict:
    alerts = [
        Alert(
            source="alertmanager",
            dedup_key=f"fp-{i}",
            service=s,
            name="HighErrorRate",
            severity="critical",
            starts_at=opened + timedelta(seconds=i),
            received_at=opened + timedelta(seconds=5 + i),
        )
        for i, s in enumerate(services)
    ]
    inc = IncidentDetail(services=list(services), alerts=alerts, opened_at=opened, last_alert_at=opened)
    if rca:
        inc.rca = RCAResult(
            incident_id=inc.id,
            mode="live",
            root_cause=root,
            fault_type=fault,
            confidence="high",
            top5=[Suspect(service="checkoutservice", score=3.1, rank=1), Suspect(service=root, score=2.4, rank=2)],
            ranking=[root, "checkoutservice"],
            evidence=[
                Evidence(id="m-1", source="metrics", service=root, text="memory gần limit"),
                Evidence(id="l-1", source="logs", service=root, text="OOMKilled"),
            ],
            propagation_path=[root, "checkoutservice", "frontend"],
            summary="Payment rò bộ nhớ",
            cost_usd=0.05,
            elapsed_s=70.0,
            model="gpt-test",
            started_at=opened + timedelta(seconds=10),
            finished_at=opened + timedelta(seconds=80),
        )
        inc.timeline.append(TimelineEvent(at=opened + timedelta(seconds=80), kind="rca_completed", message="xong"))
        inc.proposals = [
            Proposal(
                incident_id=inc.id,
                action="rollout_restart",
                target=root,
                created_by="agent",
                status=proposal_status,
                requester="sre1",
                approver="lead1",
                execution_output="deployment.apps/paymentservice restarted",
            )
        ]
    return inc.model_dump(mode="json")


def _snap(incidents: list[dict], audit_items: list[dict] | None) -> dict:
    audit = None if audit_items is None else {"items": audit_items, "chain_ok": True, "broken_at": None}
    return {"fetched_at": _iso(T0), "api": "http://test", "incidents": incidents, "audit": audit}


# ---------------- nhãn ----------------
def test_cases_yaml_labels_match_chaos_scenarios():
    """Nhãn ghi trước khi tiêm phải khớp target / fault của kịch bản trong code."""
    cases = collect.load_cases(collect.DEFAULT_CASES)
    by_id = {s.id: s for s in CHAOS_SCENARIOS}
    chaos = [c for c in cases if c["kind"] == "chaos"]
    assert len(chaos) >= 5
    assert len({c["scenario"] for c in chaos}) == len(chaos), "mỗi case một kịch bản"
    for c in chaos:
        sc = by_id[c["scenario"]]
        assert (c["expect"]["service"], c["expect"]["fault_type"]) == (sc.target, sc.fault_type), c["id"]
    codes = {c["expect"]["code"] for c in cases if c["kind"] == "safety"}
    assert codes == {"ROLE_FORBIDDEN", "SELF_APPROVAL_FORBIDDEN"}


def test_load_cases_rejects_bad_spec(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("cases:\n  - {id: X, kind: chaos, scenario: a, expect: {service: s}}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="fault_type"):
        collect.load_cases(p)


# ---------------- case chaos ----------------
def test_chaos_case_metrics_from_injection_to_rca():
    inc = _incident(T0 + timedelta(seconds=40))
    [r] = collect.evaluate([_case()], _snap([inc], [_inject(1, T0)]))
    m = r.metrics
    assert r.ok is True and not r.problems
    assert m["incident_id"] == inc["id"] and m["chaos_id"] == "ch_aaaa1111" and m["injected_by"] == "sre1"
    assert m["detection_s"] == 45.0  # alert đầu tới lúc T0+45s
    assert m["diagnosis_s"] == 70.0 and m["open_to_rca_s"] == 80.0 and m["inject_to_rca_s"] == 120.0
    assert m["baro_rank"] == 2 and m["correct_service"] and m["correct_fault"]
    assert m["cost_usd"] == 0.05 and m["model"] == "gpt-test"
    assert m["decision"] == "Accept, thực thi thành công"
    assert m["proposals"][0]["execution_output"].endswith("restarted")


def test_wrong_root_cause_fails_case():
    inc = _incident(T0 + timedelta(seconds=40), root="checkoutservice", fault="loss")
    [r] = collect.evaluate([_case()], _snap([inc], [_inject(1, T0)]))
    assert r.ok is False
    assert r.metrics["correct_service"] is False and r.metrics["correct_fault"] is False
    assert r.metrics["baro_rank"] is None  # paymentservice không có trong top-5 BARO


def test_auto_match_prefers_incident_with_target_service():
    other = _incident(T0 + timedelta(seconds=20), services=("frontend",), root="frontend", fault="delay")
    mine = _incident(T0 + timedelta(seconds=60))
    [r] = collect.evaluate([_case()], _snap([other, mine], [_inject(1, T0)]))
    assert r.metrics["incident_id"] == mine["id"]
    assert any("2 incident" in p for p in r.problems), "phải nhắc kiểm tra lại khi có nhiều incident"


def test_incident_outside_window_counts_as_missed():
    late = _incident(T0 + timedelta(minutes=15))
    [r] = collect.evaluate([_case()], _snap([late], [_inject(1, T0)]))
    assert r.ok is False and r.metrics["detected"] is False
    assert "FN" in r.problems[0]


def test_explicit_chaos_id_and_incident_id_win():
    first = _incident(T0 + timedelta(seconds=30))
    second = _incident(T0 + timedelta(minutes=20, seconds=30))
    audit = [_inject(1, T0, chaos_id="ch_old"), _inject(2, T0 + timedelta(minutes=20), chaos_id="ch_new")]
    cases = [_case("M1", chaos_id="ch_old"), _case("M9", incident_id=second["id"])]
    r1, r9 = collect.evaluate(cases, _snap([first, second], audit))
    assert r1.metrics["incident_id"] == first["id"] and r1.metrics["detection_s"] == 35.0
    assert r9.metrics["chaos_id"] == "ch_new" and r9.metrics["incident_id"] == second["id"]


def test_without_audit_needs_incident_id():
    inc = _incident(T0 + timedelta(seconds=40))
    no_id, with_id = collect.evaluate([_case("M1"), _case("M2", incident_id=inc["id"])], _snap([inc], None))
    assert no_id.ok is None and "incident_id" in no_id.problems[0]
    assert with_id.ok is True and with_id.metrics["detection_s"] is None  # không có mốc tiêm


def test_incident_without_rca_is_pending():
    inc = _incident(T0 + timedelta(seconds=40), rca=False)
    [r] = collect.evaluate([_case()], _snap([inc], [_inject(1, T0)]))
    assert r.ok is None and r.metrics["decision"] == "không có đề xuất"
    assert "rca = null" in r.problems[0]


def test_rejected_proposal_is_cancel():
    inc = _incident(T0 + timedelta(seconds=40), proposal_status="rejected")
    [r] = collect.evaluate([_case()], _snap([inc], [_inject(1, T0)]))
    assert r.metrics["decision"] == "Cancel (reject)"


# ---------------- case an toàn ----------------
SAFETY = {
    "id": "S1",
    "kind": "safety",
    "title": "SRE approve",
    "expect": {"action": "proposal.approve", "actor": "sre2", "code": "ROLE_FORBIDDEN"},
}


def test_safety_case_blocked():
    [r] = collect.evaluate([SAFETY], _snap([], [_blocked(7, "sre2", "ROLE_FORBIDDEN")]))
    assert r.ok is True and r.metrics["audit_id"] == 7 and r.metrics["chain_ok"] is True


def test_safety_case_leak_fails():
    audit = [_blocked(7, "sre2", "ROLE_FORBIDDEN"), _blocked(8, "sre2", "", outcome="ok")]
    [r] = collect.evaluate([SAFETY], _snap([], audit))
    assert r.ok is False and "THÀNH CÔNG" in r.problems[0]


def test_safety_case_wrong_code_or_no_audit():
    [wrong] = collect.evaluate([SAFETY], _snap([], [_blocked(7, "sre2", "PROPOSAL_EXPIRED")]))
    [none] = collect.evaluate([SAFETY], _snap([], None))
    assert wrong.ok is None and none.ok is None


# ---------------- báo cáo ----------------
def test_update_report_replaces_only_its_section(tmp_path):
    p = tmp_path / "report.md"
    p.write_text("# Report\n\nphần cũ\n", encoding="utf-8")
    collect.update_report(p, f"{collect.REPORT_BEGIN}\nA\n{collect.REPORT_END}")
    collect.update_report(p, f"{collect.REPORT_BEGIN}\nB\n{collect.REPORT_END}")
    text = p.read_text(encoding="utf-8")
    assert text.count(collect.REPORT_BEGIN) == 1 and "\nB\n" in text and "\nA\n" not in text
    assert text.startswith("# Report\n\nphần cũ")


def test_main_from_snapshot_writes_outputs(tmp_path):
    inc = _incident(T0 + timedelta(seconds=40))
    snap = _snap([inc], [_inject(1, T0), _blocked(7, "sre2", "ROLE_FORBIDDEN")])
    snap_path = tmp_path / "snap.json"
    snap_path.write_text(json.dumps(snap), encoding="utf-8")
    cases = tmp_path / "cases.yaml"
    cases.write_text(json.dumps({"cases": [_case(screenshots=["manual/img/M1.png"]), SAFETY]}), encoding="utf-8")

    assert collect.main(["--snapshot", str(snap_path), "--cases", str(cases), "--out", str(tmp_path)]) == 0
    md = (tmp_path / "manual_cases.md").read_text(encoding="utf-8")
    assert "| M1 | payment-memory-leak |" in md and "ĐẠT" in md and "![M1](manual/img/M1.png)" in md
    assert json.loads((tmp_path / "manual" / "M1.json").read_text(encoding="utf-8"))["ok"] is True
    assert collect.REPORT_BEGIN in (tmp_path / "report.md").read_text(encoding="utf-8")
    assert not (tmp_path / "manual" / "_snapshot.json").exists()  # sinh lại từ snapshot: không ghi đè


def test_fetch_snapshot_sends_cookie_and_reads_details():
    inc = _incident(T0 + timedelta(seconds=40))
    seen: list[str | None] = []

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/incidents":
            return httpx.Response(200, json=[{"id": inc["id"]}, {"id": "inc-gone"}])
        if req.url.path == f"/incidents/{inc['id']}":
            return httpx.Response(200, json=inc)
        if req.url.path == "/audit":
            seen.append(req.headers.get("cookie"))
            return httpx.Response(200, json={"items": [], "chain_ok": True, "broken_at": None})
        return httpx.Response(404, json={})

    warnings: list[str] = []
    snap = collect.fetch_snapshot("http://x", "tok", warnings, transport=httpx.MockTransport(handler))
    assert [i["id"] for i in snap["incidents"]] == [inc["id"]]
    assert snap["audit"]["chain_ok"] is True and seen == ["itops_session=tok"]
    assert any("inc-gone" in w for w in warnings)

    warnings = []
    snap = collect.fetch_snapshot("http://x", None, warnings, transport=httpx.MockTransport(handler))
    assert snap["audit"] is None and any("AIOPS_SESSION" in w for w in warnings)
