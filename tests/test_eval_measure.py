"""MVP-19: chấm điểm snapshot giả theo eval/mvp_metrics.md."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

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
