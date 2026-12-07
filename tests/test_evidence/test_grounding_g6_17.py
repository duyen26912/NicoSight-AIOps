"""G6-17: luật ≥ 2 nguồn chỉ tính quan sát thật; Verifier kiểm cả ID của ruled_out; tách lý do bỏ ID."""

from __future__ import annotations

from datetime import timedelta

import pytest

from src.agents.diagnose import DiagnoseConfig, InvestigationContext, diagnose
from src.evidence.grounding import check_grounding, decide_confidence
from src.evidence.ledger import EvidenceLedger
from src.evidence.topology import build_service_graph
from src.models.rca import RuledOut, RunResult, signal_source
from tests.fixtures.fake_datasource import ROOT_CAUSE, FakeDataSource

PATH = [ROOT_CAUSE, "checkoutservice", "frontend"]


@pytest.mark.parametrize(("source", "ref", "expected"), [
    ("metrics", {"tool": "metrics.golden"}, "metrics"),
    ("logs", {"tool": "k8s.logs", "pods": ["p"]}, "logs"),
    ("traces", {"tool": "jaeger.traces"}, "traces"),
    ("metrics", {"tool": "alert"}, None),
    ("metrics", {"tool": "rank_suspects"}, None),
    ("metrics", {"tool": "fault_hint"}, None),
    ("logs", {"tool": "k8s.logs", "normal": True}, None),
    ("metrics", {"tool": "metrics.golden", "normal": True}, None),
    ("topology", {"tool": "topology.neighbors"}, None),
    ("changes", {"tool": "change_log"}, None),
    ("metrics", None, "metrics"),
])
def test_signal_source(source, ref, expected):
    assert signal_source(source, ref) == expected


def _setup():
    ds = FakeDataSource()
    w = ds.window()
    return ds, w, build_service_graph(ds.topology(w)), EvidenceLedger()


def _run(ids, ruled_out=()):
    return RunResult(ranking=[ROOT_CAUSE], root_cause=ROOT_CAUSE, fault_type="mem", propagation_path=PATH,
                     evidence_ids=list(ids), ruled_out=list(ruled_out))


def test_alert_ranking_and_normal_observations_do_not_make_two_sources():
    _, w, graph, led = _setup()
    alert = led.add("metrics", "Alert X firing", service=ROOT_CAUSE, ref={"tool": "alert"})
    rank = led.add("metrics", "Tầng thống kê xếp hạng 1", service=ROOT_CAUSE, ref={"tool": "rank_suspects"})
    quiet = led.add("logs", "không thấy dòng log lỗi", service=ROOT_CAUSE, ref={"tool": "k8s.logs", "normal": True})
    rep = check_grounding(_run([alert.id, rank.id, quiet.id]), led, graph, w)
    assert rep.sources == set() and rep.grounded_ids == [alert.id, rank.id, quiet.id]
    assert decide_confidence([_run([])], [rep]) == ("uncertain", "insufficient_sources")

    err = led.add("logs", "OOMKilled x3", service=ROOT_CAUSE, ref={"tool": "k8s.pods"})
    met = led.add("metrics", "memory 95% [bất thường]", service=ROOT_CAUSE, ref={"tool": "metrics.resources"})
    rep = check_grounding(_run([alert.id, err.id, met.id]), led, graph, w)
    assert rep.sources == {"logs", "metrics"}
    assert decide_confidence([_run([])], [rep]) == ("medium", None)


def test_dropped_reasons_split_missing_and_out_of_window():
    _, w, graph, led = _setup()
    late = led.add("metrics", "đỉnh sau cửa sổ", service=ROOT_CAUSE, observed_at=w.end + timedelta(hours=1))
    ok = led.add("logs", "OOMKilled", service=ROOT_CAUSE)
    rep = check_grounding(_run([ok.id, late.id, "t-99"]), led, graph, w)
    assert rep.grounded_ids == [ok.id]
    assert rep.dropped_ids == [late.id, "t-99"]
    assert rep.dropped_reasons == {late.id: "out_of_window", "t-99": "missing"}


def test_ruled_out_ids_are_checked_against_the_ledger():
    _, w, graph, led = _setup()
    ok = led.add("logs", "OOMKilled", service=ROOT_CAUSE)
    other = led.add("logs", "checkoutservice: không thấy dòng log lỗi", service="checkoutservice",
                    ref={"tool": "k8s.logs", "normal": True})
    run = _run([ok.id], ruled_out=[RuledOut(service="checkoutservice", reason="bình thường",
                                             evidence_ids=[other.id, "m-404"])])
    rep = check_grounding(run, led, graph, w)
    assert rep.ruled_out_grounded_ids == [other.id]
    assert rep.ruled_out_dropped_ids == ["m-404"] and rep.dropped_reasons["m-404"] == "missing"
    assert rep.grounding_rate == 1.0  # tỉ lệ grounding vẫn đo trên kết luận chính (eval không đổi định nghĩa)


@pytest.mark.asyncio
async def test_diagnose_keeps_ruled_out_evidence_and_strips_invented_ids():
    async def investigator(ctx: InvestigationContext) -> RunResult:
        log = ctx.ledger.add("logs", "OOMKilled x3", service=ROOT_CAUSE, ref={"tool": "k8s.pods"})
        met = ctx.ledger.add("metrics", "memory 95% [bất thường]", service=ROOT_CAUSE,
                             ref={"tool": "metrics.resources"})
        quiet = ctx.ledger.add("logs", "checkoutservice: không thấy dòng log lỗi", service="checkoutservice",
                               ref={"tool": "k8s.logs", "normal": True})
        return RunResult(ranking=[ROOT_CAUSE, "checkoutservice"], root_cause=ROOT_CAUSE, fault_type="mem",
                         propagation_path=PATH, evidence_ids=[met.id, log.id],
                         ruled_out=[RuledOut(service="checkoutservice", reason="log sạch",
                                             evidence_ids=[quiet.id, "t-77"])])

    rca = await diagnose(FakeDataSource(), incident_id="case-1", mode="replay", config=DiagnoseConfig(),
                         investigator=investigator)
    assert rca.confidence == "medium"
    kept = {e.id for e in rca.evidence}
    quiet_id = rca.runs[0].ruled_out[0].evidence_ids[0]
    assert quiet_id in kept and "t-77" not in kept
    assert rca.ruled_out[0].evidence_ids == [quiet_id]  # ID bịa bị bỏ khỏi lý do loại trừ
    assert rca.runs[0].ruled_out[0].evidence_ids == [quiet_id, "t-77"]  # runs giữ câu trả lời gốc
    assert "lý do loại trừ không kiểm được: t-77" in rca.summary
