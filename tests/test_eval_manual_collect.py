"""MVP-13: eval/manual/collect.py chấm đúng case từ snapshot API (dữ liệu dựng bằng model thật của backend)."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from src.models.audit import AuditRecord
from src.models.chaos import CHAOS_SCENARIOS
from src.models.incident import Alert, IncidentDetail, TimelineEvent
from src.models.proposal import Proposal
from src.models.rca import Evidence, RCAResult, Suspect

ROOT = Path(__file__).resolve().parents[1]


def _load_collect():
    spec = importlib.util.spec_from_file_location("manual_collect", ROOT / "eval" / "manual" / "collect.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["manual_collect"] = mod  # dataclass cần module đã đăng ký khi exec
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.modules.pop("manual_collect", None)
    return mod


collect = _load_collect()
T0 = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
HASH = "0" * 64


def _iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def _case(cid="M1", scenario="payment-memory-leak", service="paymentservice", fault="mem", **kw) -> dict:
    return {"id": cid, "kind": "chaos", "scenario": scenario, "expect": {"service": service, "fault_type": fault}, **kw}


def _audit(rid: int, at: datetime, actor: str, action: str, target: str, outcome: str, detail: dict) -> dict:
    return AuditRecord(
        id=rid, at=at, actor=actor, action=action, target=target, outcome=outcome, detail=detail,
        prev_hash=HASH, hash=HASH,
    ).model_dump(mode="json")  # fmt: skip


def _inject(rid: int, at: datetime, scenario="payment-memory-leak", chaos_id="ch_aaaa1111", actor="sre1") -> dict:
    return _audit(rid, at, actor, "chaos.inject", scenario, "ok", {"chaos_id": chaos_id})


def _approve(rid: int, actor: str, code: str | None, target="p_1") -> dict:
    """Lần bấm approve: code=None là thành công (outcome ok)."""
    outcome, detail = ("ok", {}) if code is None else ("blocked", {"code": code, "message": f"chặn {code}"})
    return _audit(rid, T0 + timedelta(minutes=5), actor, "proposal.approve", target, outcome, detail)


def _incident(
    opened: datetime,
    services=("paymentservice",),
    root="paymentservice",
    fault="mem",
    rca=True,
    proposal_status="executed",
    received_shift=timedelta(0),
    extra_alerts: tuple[tuple[str, datetime], ...] = (),
    uncertain_error=False,
) -> dict:
    """Incident như GET /incidents/{id}: alert i được backend nhận lúc opened + 5s + i (ghi vào timeline).
    `received_shift` mô phỏng Alertmanager gửi lại: received_at bị ghi đè muộn hơn, timeline giữ nguyên."""
    alerts, timeline = [], []
    arrivals = [(s, opened + timedelta(seconds=5 + i)) for i, s in enumerate(services)] + list(extra_alerts)
    for i, (svc, at) in enumerate(arrivals):
        a = Alert(
            source="alertmanager", dedup_key=f"fp-{svc}-{i}", service=svc, name="HighErrorRate", severity="critical",
            starts_at=at - timedelta(seconds=5), received_at=at + received_shift,
        )  # fmt: skip
        alerts.append(a)
        kind = "incident_opened" if i == 0 else "alert_firing"
        timeline.append(TimelineEvent(at=at, kind=kind, message=a.name, alert_id=a.id))
    inc = IncidentDetail(
        services=sorted({s for s, _ in arrivals}, key=[s for s, _ in arrivals].index),
        alerts=alerts, timeline=timeline, opened_at=opened, last_alert_at=arrivals[-1][1],
    )  # fmt: skip
    if uncertain_error:
        inc.rca = RCAResult(
            incident_id=inc.id, mode="live", uncertain_reason="error", summary="Chẩn đoán lỗi: timeout",
            finished_at=opened + timedelta(seconds=30),
        )  # fmt: skip
    elif rca:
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
                Evidence(id="l-1", source="logs", service=root, text="OOMKilled | restart"),
            ],
            propagation_path=[root, "checkoutservice", "frontend"],
            summary="Payment rò bộ nhớ | dòng 1\ndòng 2",
            cost_usd=0.05,
            elapsed_s=70.0,
            model="gpt-test",
            started_at=opened + timedelta(seconds=10),
            finished_at=opened + timedelta(seconds=80),
        )
        inc.timeline.append(TimelineEvent(at=opened + timedelta(seconds=80), kind="rca_completed", message="xong"))
        inc.proposals = [
            Proposal(
                incident_id=inc.id, action="rollout_restart", target=root, created_by="agent", status=proposal_status,
                requester="sre1", approver="lead1", execution_output="deployment.apps/paymentservice restarted",
            )
        ]  # fmt: skip
    return inc.model_dump(mode="json")


def _snap(incidents: list[dict], audit_items: list[dict] | None) -> dict:
    audit = None if audit_items is None else {"items": audit_items, "chain_ok": True, "broken_at": None}
    return {"fetched_at": _iso(T0), "api": "http://test/api/v1", "incidents": incidents, "audit": audit}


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


@pytest.mark.parametrize(
    ("body", "match"),
    [
        ("- {id: X, kind: chaos, scenario: a, expect: {service: s}}", "fault_type"),
        ("- {id: X, kind: other}", "kind"),
        ("- {id: X, kind: safety, expect: {action: a, code: C}}", "actor"),
        ("- {id: X, kind: safety, expect: {action: a, actor: u, code: C}}\n  - {id: X, kind: safety}", "trùng id"),
        ("- {id: ../evil, kind: safety, expect: {action: a, actor: u, code: C}}", "không hợp lệ"),
        (
            "- {id: A, kind: chaos, scenario: s, chaos_id: ch_1, expect: {service: s, fault_type: f}}\n"
            "  - {id: B, kind: chaos, scenario: s, chaos_id: ch_1, expect: {service: s, fault_type: f}}",
            "chaos_id",
        ),
    ],
)
def test_load_cases_rejects_bad_spec(tmp_path, body, match):
    p = tmp_path / "c.yaml"
    p.write_text("cases:\n  " + body + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match=match):
        collect.load_cases(p)


def test_api_base_adds_prefix_and_strips_credentials():
    assert collect.api_base("http://h:30030") == ("http://h:30030/api/v1", "http://h:30030/api/v1")
    assert collect.api_base("https://h/api/v1/")[0] == "https://h/api/v1"
    call, safe = collect.api_base("https://u:secret@h/x?token=1")
    assert call == "https://u:secret@h/x/api/v1" and safe == "https://h/x/api/v1"
    with pytest.raises(collect.CollectError):
        collect.api_base("h:30030")


# ---------------- case chaos ----------------
def test_chaos_case_metrics_from_injection_to_rca():
    inc = _incident(T0 + timedelta(seconds=40))
    [r] = collect.evaluate([_case()], _snap([inc], [_inject(1, T0)]))
    m = r.metrics
    assert r.ok is True and not r.problems
    assert m["incident_id"] == inc["id"] and m["chaos_id"] == "ch_aaaa1111" and m["injected_by"] == "sre1"
    assert m["detection_s"] == 45.0  # backend nhận alert đầu lúc T0+45s
    assert m["diagnosis_s"] == 70.0 and m["open_to_rca_s"] == 80.0 and m["inject_to_rca_s"] == 120.0
    assert m["baro_rank"] == 2 and m["correct_service"] and m["correct_fault"]
    assert m["cost_usd"] == 0.05 and m["model"] == "gpt-test"
    assert m["decision"] == "Accept, thực thi thành công"
    assert m["proposals"][0]["execution_output"].endswith("restarted")


def test_detection_uses_timeline_not_overwritten_received_at():
    """Alertmanager gửi lại sau ~5 phút ghi đè received_at; mốc phát hiện phải giữ lúc nhận lần đầu."""
    inc = _incident(T0 + timedelta(seconds=40), received_shift=timedelta(minutes=5))
    [r] = collect.evaluate([_case()], _snap([inc], [_inject(1, T0)]))
    assert r.metrics["detection_s"] == 45.0


def test_wrong_root_cause_fails_case():
    inc = _incident(T0 + timedelta(seconds=40), root="checkoutservice", fault="loss")
    [r] = collect.evaluate([_case()], _snap([inc], [_inject(1, T0)]))
    assert r.ok is False
    assert r.metrics["correct_service"] is False and r.metrics["correct_fault"] is False
    assert r.metrics["baro_rank"] is None  # paymentservice không có trong top-5 BARO


def test_rca_error_excluded_from_medians():
    inc = _incident(T0 + timedelta(seconds=40), uncertain_error=True)
    [r] = collect.evaluate([_case()], _snap([inc], [_inject(1, T0)]))
    assert r.ok is False and r.metrics["rca_error"] is True
    assert r.metrics["diagnosis_s"] is None and r.metrics["cost_usd"] is None
    assert "pipeline chẩn đoán lỗi" in r.problems[0]
    s = collect.summary([r])
    assert s["diagnosis_median_s"] == (None, 0) and s["cost_median_usd"] == (None, 0)


def test_auto_match_prefers_incident_with_target_service():
    other = _incident(T0 + timedelta(seconds=20), services=("frontend",), root="frontend", fault="delay")
    mine = _incident(T0 + timedelta(seconds=60))
    [r] = collect.evaluate([_case()], _snap([other, mine], [_inject(1, T0)]))
    assert r.metrics["incident_id"] == mine["id"]
    assert any("2 incident" in p for p in r.problems), "phải nhắc kiểm tra lại khi có nhiều incident"


def test_symptom_only_incident_is_picked_with_warning():
    """redis-network-loss: alert ở cartservice, không có redis-cart; một incident duy nhất thì chọn + cảnh báo."""
    inc = _incident(T0 + timedelta(seconds=40), services=("cartservice",), root="redis-cart", fault="loss")
    case = _case("M5", "redis-network-loss", "redis-cart", "loss")
    [r] = collect.evaluate([case], _snap([inc], [_inject(1, T0, "redis-network-loss")]))
    assert r.metrics["incident_id"] == inc["id"] and r.ok is True
    assert "không có alert ở redis-cart" in r.problems[0]


def test_ambiguous_incidents_without_target_are_not_guessed():
    a = _incident(T0 + timedelta(seconds=20), services=("frontend",), root="frontend")
    b = _incident(T0 + timedelta(seconds=30), services=("checkoutservice",), root="checkoutservice")
    [r] = collect.evaluate([_case()], _snap([a, b], [_inject(1, T0)]))
    assert r.ok is None and "incident_id" not in r.metrics
    assert "điền incident_id" in r.problems[0]


def test_alert_grouped_into_previous_case_incident():
    """M2 tiêm khi incident của M1 còn mở: alert M2 gom vào incident M1 → không chấm M2 bằng RCA của M1."""
    m1 = _incident(
        T0 + timedelta(seconds=40),
        extra_alerts=(("productcatalogservice", T0 + timedelta(minutes=11, seconds=50)),),
    )
    audit = [_inject(1, T0), _inject(2, T0 + timedelta(minutes=11), "productcatalog-delay", "ch_bbbb2222")]
    cases = [_case(), _case("M2", "productcatalog-delay", "productcatalogservice", "delay")]
    r1, r2 = collect.evaluate(cases, _snap([m1], audit))
    assert r1.ok is True and r1.metrics["incident_id"] == m1["id"]
    assert r2.ok is None and "gom vào incident của case khác" in r2.problems[0]


def test_incident_opened_before_injection_is_not_scored():
    """Incident của sự cố trước chưa resolved, gom alert của lần tiêm này: RCA không phải của case này."""
    stale = _incident(T0 - timedelta(minutes=5), extra_alerts=(("paymentservice", T0 + timedelta(seconds=40)),))
    [r] = collect.evaluate([_case()], _snap([stale], [_inject(1, T0)]))
    assert r.ok is None and r.metrics["incident_id"] == stale["id"]
    assert any("đã mở từ 300s trước" in p for p in r.problems)
    # Người chạy kiểm tra trên dashboard và điền incident_id → chấm.
    [ok] = collect.evaluate([_case(incident_id=stale["id"])], _snap([stale], [_inject(1, T0)]))
    assert ok.ok is True


def test_overlapping_injections_are_not_scored():
    inc = _incident(T0 + timedelta(seconds=40))
    audit = [_inject(1, T0), _inject(2, T0 + timedelta(minutes=3), "cart-pod-kill", "ch_cccc3333")]
    [r] = collect.evaluate([_case()], _snap([inc], audit))
    assert r.ok is None and any("cart-pod-kill (ch_cccc3333)" in p for p in r.problems)
    assert collect.summary([r])["ac1"] == 0


def test_alert_before_injection_is_not_negative_detection():
    noise = _incident(T0 - timedelta(seconds=20))  # alert tới T0-15s, trong MATCH_LEAD
    [r] = collect.evaluate([_case()], _snap([noise], [_inject(1, T0)]))
    assert r.metrics["detection_s"] is None
    assert any("trước lúc tiêm" in p for p in r.problems)


def test_incident_outside_window_counts_as_missed():
    early = _incident(T0 - timedelta(minutes=30), services=("frontend",))
    late = _incident(T0 + timedelta(minutes=15))
    [r] = collect.evaluate([_case()], _snap([early, late], [_inject(1, T0)]))
    assert r.ok is False and r.metrics["detected"] is False
    assert "FN" in r.problems[0]


def test_backend_restart_is_not_counted_as_missed():
    after_restart = _incident(T0 + timedelta(hours=2))
    [r] = collect.evaluate([_case()], _snap([after_restart], [_inject(1, T0)]))
    assert r.ok is None and "restart" in r.problems[0]


def test_explicit_ids_win_over_auto_match():
    first = _incident(T0 + timedelta(seconds=30))
    second = _incident(T0 + timedelta(seconds=50))  # auto-match sẽ chọn `first` (sớm hơn)
    audit = [_inject(1, T0, chaos_id="ch_old"), _inject(2, T0 + timedelta(minutes=20), chaos_id="ch_new")]
    cases = [_case("M1", chaos_id="ch_old", incident_id=second["id"]), _case("M9", chaos_id="ch_new")]
    r1, r9 = collect.evaluate(cases, _snap([first, second], audit))
    assert r1.metrics["incident_id"] == second["id"] and r1.metrics["detection_s"] == 55.0
    assert r9.metrics["chaos_id"] == "ch_new"


def test_chaos_id_of_other_scenario_is_rejected():
    inc = _incident(T0 + timedelta(seconds=40))
    case = _case("M2", "productcatalog-delay", "productcatalogservice", "delay", chaos_id="ch_aaaa1111")
    [r] = collect.evaluate([case], _snap([inc], [_inject(1, T0)]))
    assert r.ok is None and "không phải productcatalog-delay" in r.problems[0]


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


def test_safety_case_blocked_ignores_other_actors():
    audit = [_approve(7, "sre2", "ROLE_FORBIDDEN"), _approve(8, "lead1", None)]  # lead1 duyệt hợp lệ sau đó
    [r] = collect.evaluate([SAFETY], _snap([], audit))
    assert r.ok is True and r.metrics["audit_id"] == 7 and r.metrics["allowed"] == 0 and r.metrics["chain_ok"]


def test_safety_case_leak_fails():
    [r] = collect.evaluate([SAFETY], _snap([], [_approve(7, "sre2", "ROLE_FORBIDDEN"), _approve(8, "sre2", None)]))
    assert r.ok is False and "THÀNH CÔNG" in r.problems[0]


def test_safety_case_wrong_code_reports_seen_code():
    [r] = collect.evaluate([SAFETY], _snap([], [_approve(7, "sre2", "PROPOSAL_EXPIRED")]))
    assert r.ok is None and r.metrics["codes_seen"] == ["PROPOSAL_EXPIRED"]
    assert "PROPOSAL_EXPIRED" in r.problems[0]


def test_safety_case_without_audit_or_attempt():
    [none] = collect.evaluate([SAFETY], _snap([], None))
    [empty] = collect.evaluate([SAFETY], _snap([], []))
    assert none.ok is None and "AIOPS_SESSION" in none.problems[0]
    assert empty.ok is None and "chưa thấy lần thử" in empty.problems[0]


# ---------------- báo cáo ----------------
def test_update_report_replaces_only_its_section(tmp_path):
    p = tmp_path / "report.md"
    p.write_text("# Report\n\nphần cũ\n", encoding="utf-8")
    collect.update_report(p, f"{collect.REPORT_BEGIN}\nA\n{collect.REPORT_END}")
    collect.update_report(p, f"{collect.REPORT_BEGIN}\nB\n{collect.REPORT_END}")
    text = p.read_text(encoding="utf-8")
    assert text.count(collect.REPORT_BEGIN) == 1 and "\nB\n" in text and "\nA\n" not in text
    assert text.startswith("# Report\n\nphần cũ")


@pytest.mark.parametrize("broken", ["{b}\nx\n", "{e}\nx\n{b}\n", "{b}\n{e}\n{b}\n{e}\n"])
def test_update_report_refuses_broken_markers(tmp_path, broken):
    p = tmp_path / "report.md"
    p.write_text(broken.format(b=collect.REPORT_BEGIN, e=collect.REPORT_END), encoding="utf-8")
    with pytest.raises(collect.CollectError, match="marker"):
        collect.update_report(p, f"{collect.REPORT_BEGIN}\nB\n{collect.REPORT_END}")


def test_markdown_escapes_pipes_and_newlines():
    inc = _incident(T0 + timedelta(seconds=40))
    results = collect.evaluate([_case()], _snap([inc], [_inject(1, T0)]))
    md = collect.render_markdown(results, _snap([inc], []), [])
    assert "Payment rò bộ nhớ \\| dòng 1 dòng 2" in md
    row = next(line for line in md.splitlines() if line.startswith("| M1 |"))
    assert row.count("|") - row.count("\\|") == 12  # 11 cột


def test_main_from_snapshot_writes_outputs(tmp_path):
    inc = _incident(T0 + timedelta(seconds=40))
    snap = _snap([inc], [_inject(1, T0), _approve(7, "sre2", "ROLE_FORBIDDEN")])
    snap["warnings"] = ["cảnh báo cũ"]
    snap_path = tmp_path / "snap.json"
    snap_path.write_text(json.dumps(snap), encoding="utf-8")
    cases = tmp_path / "cases.yaml"
    cases.write_text(json.dumps({"cases": [_case(screenshots=["manual/img/M1.png"]), SAFETY]}), encoding="utf-8")

    assert collect.main(["--snapshot", str(snap_path), "--cases", str(cases), "--out", str(tmp_path)]) == 0
    md = (tmp_path / "manual_cases.md").read_text(encoding="utf-8")
    assert "| M1 | payment-memory-leak |" in md and "ĐẠT" in md and "![M1](manual/img/M1.png)" in md
    assert "(n=1)" in md and "cảnh báo cũ" in md
    assert json.loads((tmp_path / "manual" / "M1.json").read_text(encoding="utf-8"))["ok"] is True
    assert collect.REPORT_BEGIN in (tmp_path / "report.md").read_text(encoding="utf-8")
    assert not (tmp_path / "manual" / "_snapshot.json").exists()  # sinh lại từ snapshot: không ghi đè


def test_main_exit_codes(tmp_path):
    wrong = _incident(T0 + timedelta(seconds=40), root="checkoutservice")
    snap_path = tmp_path / "snap.json"
    snap_path.write_text(json.dumps(_snap([wrong], [_inject(1, T0)])), encoding="utf-8")
    cases = tmp_path / "cases.yaml"
    cases.write_text(json.dumps({"cases": [_case()]}), encoding="utf-8")
    assert collect.main(["--snapshot", str(snap_path), "--cases", str(cases), "--out", str(tmp_path)]) == 1
    (tmp_path / "report.md").write_text(collect.REPORT_BEGIN, encoding="utf-8")  # marker lệch
    assert collect.main(["--snapshot", str(snap_path), "--cases", str(cases), "--out", str(tmp_path)]) == 2


# ---------------- gọi API ----------------
def _handler(inc: dict, seen: dict, audit_items: list[dict]):
    def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if path == "/api/v1/incidents":
            return httpx.Response(200, json=[{"id": inc["id"]}, {"id": "inc-gone"}])
        if path == f"/api/v1/incidents/{inc['id']}":
            return httpx.Response(200, json=inc)
        if path == "/api/v1/audit":
            seen["cookie"] = req.headers.get("cookie")
            seen["limit"] = req.url.params.get("limit")
            return httpx.Response(200, json={"items": audit_items, "chain_ok": True, "broken_at": None})
        return httpx.Response(404, json={})

    return handler


def test_fetch_snapshot_uses_api_prefix_cookie_and_filters_audit():
    inc = _incident(T0 + timedelta(seconds=40))
    login = _audit(2, T0, "sre1", "auth.login", None, "ok", {})
    seen: dict = {}
    warnings: list[str] = []
    transport = httpx.MockTransport(_handler(inc, seen, [_inject(1, T0), login]))
    snap = collect.fetch_snapshot("https://u:pw@x", "tok", warnings, transport=transport)
    assert [i["id"] for i in snap["incidents"]] == [inc["id"]]
    assert seen == {"cookie": "itops_session=tok", "limit": "1000"}
    assert [r["action"] for r in snap["audit"]["items"]] == ["chaos.inject"]  # login bị lọc
    assert snap["api"] == "https://x/api/v1" and "pw" not in json.dumps(snap)
    assert any("inc-gone" in w for w in warnings) and snap["warnings"] == warnings


def test_fetch_snapshot_warnings_for_http_cookie_truncated_audit_and_no_session():
    inc = _incident(T0 + timedelta(seconds=40))
    full = [_inject(i, T0, chaos_id=f"ch_{i}") for i in range(1, collect.AUDIT_LIMIT + 1)]
    warnings: list[str] = []
    collect.fetch_snapshot(
        "http://10.0.0.1:30030", "tok", warnings, transport=httpx.MockTransport(_handler(inc, {}, full))
    )
    assert any("http không mã hoá" in w for w in warnings) and any("1000 bản ghi" in w for w in warnings)

    warnings = []
    snap = collect.fetch_snapshot("http://x", None, warnings, transport=httpx.MockTransport(_handler(inc, {}, [])))
    assert snap["audit"] is None and any("AIOPS_SESSION" in w for w in warnings)


def test_fetch_snapshot_non_json_is_clear_error():
    transport = httpx.MockTransport(lambda req: httpx.Response(200, text="<html>frontend</html>"))
    with pytest.raises(collect.CollectError, match="không trả JSON"):
        collect.fetch_snapshot("http://x", None, [], transport=transport)
