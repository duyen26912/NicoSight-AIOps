"""MVP-19: chấm điểm snapshot giả theo eval/mvp_metrics.md."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("measure", ROOT / "eval/live/measure.py")
measure = importlib.util.module_from_spec(spec)
spec.loader.exec_module(measure)

START = "2026-11-18T05:00:00+00:00"


def _rca(root, fault, top5, *, conf="high", reason=None, cost=0.02, cited=("m-1", "t-1"), kept=("m-1", "t-1")):
    return {
        "root_cause": root if conf != "uncertain" else None,
        "fault_type": fault if conf != "uncertain" else None,
        "confidence": conf,
        "uncertain_reason": reason,
        "top5": [{"service": s} for s in top5],
        "runs": [{"evidence_ids": list(cited)}],
        "evidence": [{"id": e} for e in kept],
        "cost_usd": cost,
        "model": "gpt-6-luna",
        "finished_at": "2026-11-18T05:03:00+00:00",
        "recommendation": {"action": "rollout_restart", "target": root} if conf != "uncertain" else None,
    }


def _inc(iid, opened="2026-11-18T05:01:30+00:00", rca=None):
    return {"id": iid, "opened_at": opened, "status": "awaiting_approval", "services": ["frontend"], "rca": rca,
            "proposals": [{"status": "draft"}] if rca and rca["confidence"] != "uncertain" else []}


def _snap(cid, scenario, incidents, **kw):
    return {"case": {"id": cid}, "chaos": {"id": f"ch_{cid}", "started_at": START,
                                          "expires_at": "2026-11-18T05:10:00+00:00"},
            "clean_before": kw.get("clean", True),
            "backend": {"restarted": kw.get("restarted", False), "after": {"image": "img:sha"}},
            "incidents": incidents, "host": [{"mem_available_mb": 3000, "load1": 1.5}]}


PLAN = {"batch": "t", "purpose": "dev", "cases": [
    {"id": "c01", "scenario": "productcatalog-delay", "service": "productcatalogservice", "fault_type": "delay"},
    {"id": "c02", "scenario": "currency-cpu-stress", "service": "currencyservice", "fault_type": "cpu"},
    {"id": "c03", "scenario": "payment-memory-leak", "service": "paymentservice", "fault_type": "mem"},
    {"id": "c04", "scenario": "cart-pod-kill", "service": "cartservice", "fault_type": "pod_failure"},
    {"id": "c05", "scenario": "redis-network-loss", "service": "redis-cart", "fault_type": "loss"},
    {"id": "c06", "scenario": "recommendation-pod-failure", "service": "recommendationservice",
     "fault_type": "pod_failure"},
]}


def _batch(tmp_path, quiet=True):
    b = tmp_path / "t"
    (b / "cases").mkdir(parents=True)
    (b / "plan.yaml").write_text(yaml.safe_dump(PLAN), encoding="utf-8")
    snaps = [
        # đúng cả service + fault
        _snap("c01", "productcatalog-delay", [_inc("inc-1", rca=_rca("productcatalogservice", "delay",
                                                                      ["productcatalogservice", "frontend"]))]),
        # đúng service, sai fault; 2 incident (phân mảnh)
        _snap("c02", "currency-cpu-stress", [
            _inc("inc-2", rca=_rca("currencyservice", "delay", ["frontend", "currencyservice"])),
            _inc("inc-2b", opened="2026-11-18T05:06:00+00:00"),
        ]),
        # uncertain, BARO top-3 có nhãn
        _snap("c03", "payment-memory-leak", [_inc("inc-3", rca=_rca(None, None, ["checkoutservice", "paymentservice"],
                                                                    conf="uncertain",
                                                                    reason="insufficient_sources", cost=0.05))]),
        # bỏ sót
        _snap("c04", "cart-pod-kill", []),
        # sai nghiêm, đúng nới; 1 evidence bị Verifier bỏ
        _snap("c05", "redis-network-loss", [_inc("inc-5", rca=_rca("cartservice", "loss", ["cartservice"],
                                                                   cited=("m-1", "t-1", "l-9"), cost=0.08))]),
        # bị loại: môi trường bẩn
        _snap("c06", "recommendation-pod-failure", [_inc("inc-6")], clean=False),
    ]
    for s in snaps:
        (b / "cases" / f"{s['case']['id']}.json").write_text(json.dumps(s), encoding="utf-8")
    if quiet:
        (b / "quiet.json").write_text(json.dumps({"hours": 4, "incidents": [{"id": "inc-q"}]}), encoding="utf-8")
    return b


def test_metrics_follow_definitions(tmp_path):
    b = _batch(tmp_path)
    res = tmp_path / "results"
    assert measure.main([str(b), "--results", str(res), "--labels-out", str(tmp_path / "labels.yaml")]) == 0
    out = json.loads((b / "score.json").read_text(encoding="utf-8"))
    m, extra = out["metrics"], out["extra"]
    assert m["n"] == 5 and m["n_excluded"] == 1
    assert m["detection.one_incident_rate"] == 0.6  # c01, c03, c05
    assert m["detection.miss_rate"] == 0.2  # c04
    assert m["detection.fp_per_8h"] == 2.0  # 1 incident / 4 giờ
    assert m["latency.detection_median_s"] == 90.0
    assert m["latency.diagnosis_median_s"] == 90.0
    assert m["rca.uncertain_rate"] == 0.25
    assert m["rca.ac1_service"] == 0.5  # c01, c02 trên 4 case có RCA
    assert m["rca.ac1_service_fault"] == 0.25
    assert m["baro.ac1_service"] == 0.25  # chỉ c01 có nhãn ở top-1
    assert m["baro.ac3_service"] == 0.75  # c01, c02, c03
    assert m["rca.grounding_rate"] == round(8 / 9, 3)  # c05: l-9 bị Verifier bỏ
    assert m["cost.max_usd"] == 0.08
    assert extra["rca.ac1_service_lenient"] == 0.75
    assert out["result"] == "INSUFFICIENT"
    assert yaml.safe_load((tmp_path / "labels.yaml").read_text())["inc-1"]["service"] == "productcatalogservice"
    report = (res / "report.md").read_text(encoding="utf-8")
    assert report.count(measure.REPORT_BEGIN) == 1 and "c04" in report
    # chạy lại thay đúng mục, không nhân đôi
    measure.main([str(b), "--results", str(res)])
    assert (res / "report.md").read_text(encoding="utf-8").count(measure.REPORT_BEGIN) == 1


def test_missing_quiet_is_reported_not_passed(tmp_path):
    b = _batch(tmp_path, quiet=False)
    measure.main([str(b), "--results", str(tmp_path / "r"), "--no-report"])
    out = json.loads((b / "score.json").read_text(encoding="utf-8"))
    assert out["status"]["detection.fp_per_8h"] == "MISSING"
    assert not (tmp_path / "r" / "report.md").exists()


def test_verdict_rules():
    th = {"min_injections": 2}
    assert measure.verdict({"n": 1}, {"a": "PASS"}, th) == "INSUFFICIENT"
    assert measure.verdict({"n": 3}, {"a": "PASS", "b": "FAIL"}, th) == "FAIL"
    assert measure.verdict({"n": 3}, {"a": "PASS", "b": "MISSING"}, th) == "INCOMPLETE"
    assert measure.verdict({"n": 3}, {"a": "PASS"}, th) == "PASS"


# ---------------- G3-04: chia chặng phát hiện, env_resets ----------------
def _staged(cid, scenario, *, starts="05:01:30", received="05:01:45", opened="05:01:45.100000"):
    d = "2026-11-18T"
    inc = _inc("inc-" + cid, opened=f"{d}{starts}+00:00", rca=_rca("x", "delay", ["x"]))
    inc["alerts"] = [{"id": "late", "name": "Other", "service": "y", "starts_at": f"{d}05:01:00+00:00",
                      "received_at": f"{d}05:02:00+00:00"},
                     {"id": "a1", "name": "ServiceLatencyP99High", "service": "frontend",
                      "starts_at": f"{d}{starts}+00:00", "received_at": f"{d}{received}+00:00"}]
    inc["timeline"] = [{"kind": "incident_opened", "at": f"{d}{opened}+00:00", "alert_id": None},
                       {"kind": "alert_firing", "at": f"{d}{opened}+00:00", "alert_id": "a1"},
                       {"kind": "alert_firing", "at": f"{d}05:02:00+00:00", "alert_id": "late"}]
    s = _snap(cid, scenario, [inc])
    s["case"] = {"id": cid, "scenario": scenario, "service": "x", "fault_type": "delay"}
    return s


def test_stages_split_detection():
    st = measure.score_case(_staged("c01", "s"))["stages"]
    assert (st["alert_s"], st["delivery_s"], st["open_s"], st["total_s"]) == (90.0, 15.0, 0.1, 105.1)
    assert st["alert"] == "ServiceLatencyP99High" and st["received_overwritten"] is False


def test_stages_survive_received_at_overwritten_by_resend():
    st = measure.score_case(_staged("c01", "s", received="05:04:00"))["stages"]
    assert st["received_overwritten"] is True
    assert (st["alert_s"], st["delivery_s"], st["open_s"], st["total_s"]) == (90.0, 15.1, 0.0, 105.1)


def test_stages_missing_for_old_snapshots():
    s = _staged("c01", "s")
    s["incidents"][0].pop("timeline")
    row = measure.score_case(s)
    assert row["stages"] is None and row["detection_s"] == 90.0
    assert "không có" in "\n".join(measure.render_stages([row]))


def test_report_lists_stages_resets_and_unsettled_cases(tmp_path):
    b = tmp_path / "t"
    (b / "cases").mkdir(parents=True)
    (b / "plan.yaml").write_text(yaml.safe_dump(PLAN), encoding="utf-8")
    (b / "baseline.json").write_text(json.dumps({"suspect": True}), encoding="utf-8")
    s1 = _staged("c01", "productcatalog-delay")
    s1.update(env_resets=[{"deployment": "paymentservice", "pod": "p", "memory_limit_ratio": 0.83, "ok": False}],
              settle_s=640.0, settle={"baseline": "ok", "deviations": []})
    s2 = _staged("c02", "currency-cpu-stress", starts="05:03:00", received="05:03:10", opened="05:03:10")
    s2.update(settle_s=1200.0, settle={"baseline": "timeout", "deviations": ["paymentservice.cpu_cores: 1 (nền 0.01)"]})
    for s in (s1, s2):
        (b / "cases" / f"{s['case']['id']}.json").write_text(json.dumps(s), encoding="utf-8")
    assert measure.main([str(b), "--results", str(tmp_path / "r")]) == 0
    text = (tmp_path / "r" / "report.md").read_text(encoding="utf-8")
    assert "| currency-cpu-stress | 1 | 180.0 | 10.0 | 0.0 | 190.0 | 1 | ServiceLatencyP99High (frontend) |" in text
    assert "| **gộp** | 2 | 135.0 | 12.5 |" in text
    assert "c01: `paymentservice` dùng 83% memory limit — **restart lỗi**" in text
    assert "median 920.0 s, tối đa 1200.0 s" in text
    assert "c02: tiêm khi chưa về nền (paymentservice.cpu_cores" in text and "không đáng tin" in text
    out = json.loads((b / "score.json").read_text(encoding="utf-8"))
    assert out["metrics"]["n"] == 2 and out["rows"][1]["settle_s"] == 1200.0  # chưa về nền không bị loại


@pytest.mark.parametrize(("fault", "action", "expected"), [
    ("delay", None, True), ("loss", "rollout_restart", False),
    ("mem", "rollout_restart", True), ("pod_failure", None, False), ("code", None, None),
])
def test_action_appropriate_by_label_fault(fault, action, expected):
    assert measure.action_appropriate(fault, action) is expected


def _quiet(tmp_path, **over):
    q = {"start": "2026-12-03T15:00:00+00:00", "end": "2026-12-03T23:00:00+00:00", "hours": 8,
         "observed_hours": 8.0, "complete": True, "backend": {"image": "img"}, "backends": [{"uid": "u"}],
         "chaos_violations": [], "gaps": [], "host": [{"mem_available_mb": 2100, "load1": 0.4}],
         "incidents": [{"id": "inc-q", "services": ["frontend"], "opened_at": "2026-12-03T18:00:00+00:00",
                        "status": "resolved", "title": "x"}]}
    q.update(over)
    b = tmp_path / "q1"
    b.mkdir(parents=True, exist_ok=True)
    (b / "quiet.json").write_text(json.dumps(q), encoding="utf-8")
    return b


def test_quiet_only_batch_scored_into_own_report_section(tmp_path):
    """G5-13: đợt không có plan.yaml chỉ chấm fp_per_8h, ghi mục QUIET, không đụng mục MVP-19."""
    res = tmp_path / "r"
    res.mkdir()
    keep = f"intro\n{measure.REPORT_BEGIN}\nb1 table\n{measure.REPORT_END}\n"
    (res / "report.md").write_text(keep, encoding="utf-8")
    b = _quiet(tmp_path)
    assert measure.main([str(b), "--results", str(res)]) == 0
    assert json.loads((b / "score.json").read_text(encoding="utf-8"))["quiet"]["fp_per_8h"] == 1.0
    text = (res / "report.md").read_text(encoding="utf-8")
    assert text.startswith(keep) and "`inc-q`" in text and "1.0** (PASS" in text
    _quiet(tmp_path, incidents=[])
    measure.main([str(b), "--results", str(res)])
    text = (res / "report.md").read_text(encoding="utf-8")
    assert text.count(measure.QUIET_BEGIN) == 1 and "0.0** (PASS" in text and "`inc-q`" not in text


def test_quiet_from_other_batch_and_interrupted_quiet_is_missing(tmp_path):
    b = _batch(tmp_path, quiet=False)
    q = _quiet(tmp_path)
    measure.main([str(b), "--results", str(tmp_path / "r"), "--no-report", "--quiet", str(q)])
    assert json.loads((b / "score.json").read_text(encoding="utf-8"))["metrics"]["detection.fp_per_8h"] == 1.0
    _quiet(tmp_path, complete=False, observed_hours=2.5)
    measure.main([str(b), "--results", str(tmp_path / "r"), "--no-report", "--quiet", str(q)])
    assert json.loads((b / "score.json").read_text(encoding="utf-8"))["status"]["detection.fp_per_8h"] == "MISSING"


def test_change_evidence_is_scored_per_case():
    """G5-26.3: thay đổi của service nhãn có trong evidence (seen) / được agent trích (cited)."""
    rca = _rca("productcatalogservice", "delay", ["productcatalogservice", "frontend"])
    rca["evidence"] += [{"id": "c-1", "source": "changes", "service": "productcatalogservice"},
                        {"id": "c-2", "source": "changes", "service": "frontend"}]
    rca["changes"] = [{"evidence_id": "c-1", "service": "productcatalogservice", "relation": "root_cause", "cited": True}]
    snap = _snap("d01", "productcatalog-bad-deploy", [_inc("inc-d", rca=rca)])
    snap["case"] = {"id": "d01", "scenario": "productcatalog-bad-deploy", "service": "productcatalogservice",
                    "fault_type": "delay"}
    row = measure.score_case(snap)
    assert row["change_seen"] and row["change_cited"] and row["ac1"]
    plain = _snap("c01", "productcatalog-delay", [_inc("inc-1", rca=_rca("productcatalogservice", "delay", []))])
    plain["case"] = {**snap["case"], "id": "c01", "scenario": "productcatalog-delay"}
    row2 = measure.score_case(plain)
    assert not row2["change_seen"] and not row2["change_cited"]
    _, extra = measure.aggregate([{**row, "excluded": None}, {**row2, "excluded": None}], None)
    assert extra["changes.seen_rate"] == 0.5 and extra["changes.cited_rate"] == 0.5
