"""G6-17 (chủ đề B): kết quả Verifier lưu có cấu trúc vào `RCAResult.verification`; chỉ lưu thêm, không đổi quyết định."""

from __future__ import annotations

from datetime import timedelta

import pytest

from src.agents.diagnose import DiagnoseConfig, InvestigationContext, diagnose
from src.evidence.grounding import check_grounding, decide_confidence, to_verification
from src.evidence.ledger import EvidenceLedger
from src.evidence.topology import build_service_graph
from src.models.rca import RCAResult, RuledOut, RunResult
from tests.fixtures.fake_datasource import ROOT_CAUSE, FakeDataSource

PATH = [ROOT_CAUSE, "checkoutservice", "frontend"]


def _setup():
    ds = FakeDataSource()
    w = ds.window()
    return w, build_service_graph(ds.topology(w)), EvidenceLedger()


def _run(ids, path=PATH, ruled_out=(), root=ROOT_CAUSE):
    return RunResult(ranking=[root] if root else [], root_cause=root, fault_type="mem" if root else None,
                     propagation_path=path, evidence_ids=list(ids), ruled_out=list(ruled_out))


def test_to_verification_copies_report_with_reasons_and_scope():
    w, graph, led = _setup()
    log = led.add("logs", "OOMKilled", service=ROOT_CAUSE, ref={"tool": "k8s.pods"})
    late = led.add("metrics", "đỉnh sau cửa sổ", service=ROOT_CAUSE, observed_at=w.end + timedelta(hours=1))
    run = _run([log.id, late.id, "t-99"], ruled_out=[RuledOut(service="frontend", reason="x", evidence_ids=["m-404"])])
    rep = check_grounding(run, led, graph, w)
    v = to_verification(run, rep)
    assert v.grounded_ids == [log.id]
    assert [(d.id, d.reason, d.scope) for d in v.dropped] == [
        (late.id, "out_of_window", "conclusion"), ("t-99", "missing", "conclusion"), ("m-404", "missing", "ruled_out"),
    ]
    assert v.sources_counted == ["logs"] and v.sources_required == 2
    assert v.path_checked and v.path_valid and v.bad_edges == []
    # rule_reason = đúng luật decide_confidence cho một lần chạy
    assert v.rule_reason == decide_confidence([run], [rep])[1] == "insufficient_sources"


def test_to_verification_bad_edges_and_unchecked_path():
    w, graph, led = _setup()
    a = led.add("logs", "OOMKilled", service=ROOT_CAUSE, ref={"tool": "k8s.pods"})
    b = led.add("metrics", "memory 95% [bất thường]", service=ROOT_CAUSE, ref={"tool": "metrics.resources"})
    run = _run([a.id, b.id], path=[ROOT_CAUSE, "nosuchservice"])
    v = to_verification(run, check_grounding(run, led, graph, w))
    assert [(e.caller, e.callee) for e in v.bad_edges] == [("nosuchservice", ROOT_CAUSE)]
    assert v.path_checked and not v.path_valid and v.rule_reason == "path_invalid"

    none = _run([a.id], path=[], root=None)
    v = to_verification(none, check_grounding(none, led, graph, w))
    assert not v.path_checked and not v.path_valid and v.rule_reason == "insufficient_sources"


@pytest.mark.asyncio
async def test_diagnose_fills_verification_without_changing_decision():
    async def investigator(ctx: InvestigationContext) -> RunResult:
        log = ctx.ledger.add("logs", "OOMKilled x3", service=ROOT_CAUSE, ref={"tool": "k8s.pods"})
        met = ctx.ledger.add("metrics", "memory 95% [bất thường]", service=ROOT_CAUSE,
                             ref={"tool": "metrics.resources"})
        return RunResult(ranking=[ROOT_CAUSE], root_cause=ROOT_CAUSE, fault_type="mem", propagation_path=PATH,
                         evidence_ids=[met.id, log.id, "l-404"],
                         ruled_out=[RuledOut(service="frontend", reason="chỉ là caller", evidence_ids=["t-77"])])

    rca = await diagnose(FakeDataSource(), incident_id="case-1", mode="replay", config=DiagnoseConfig(),
                         investigator=investigator)
    assert rca.confidence == "medium" and rca.uncertain_reason is None
    v = rca.verification
    assert v is not None and v.rule_reason is None
    assert v.sources_counted == ["logs", "metrics"]
    assert v.grounded_ids == [e.id for e in rca.evidence if e.id in v.grounded_ids] and len(v.grounded_ids) == 2
    assert {(d.id, d.reason, d.scope) for d in v.dropped} == {("l-404", "missing", "conclusion"),
                                                             ("t-77", "missing", "ruled_out")}
    # Lưu / nạp lại qua JSON (như cột rca trong Postgres)
    assert RCAResult.model_validate(rca.model_dump(mode="json")).verification == v


def test_old_rca_without_verification_still_loads():
    raw = RCAResult(incident_id="inc-old", mode="live", uncertain_reason="timeout").model_dump(mode="json")
    raw.pop("verification")
    assert RCAResult.model_validate(raw).verification is None
