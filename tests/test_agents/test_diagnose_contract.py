"""Test contract US02-S0: RCAResult, EvidenceLedger, rank_suspects, diagnose(), chỉ đọc."""

import inspect

import pytest
from pydantic import ValidationError

from src.agents.diagnose import DiagnoseConfig, InvestigationContext, diagnose
from src.datasources.base import DataSource
from src.evidence.ledger import EvidenceLedger
from src.evidence.ranking import rank_suspects
from src.evidence.topology import build_service_graph
from src.models.rca import Evidence, RCAResult, RunResult
from tests.fixtures.fake_datasource import ROOT_CAUSE, FakeDataSource

# ---------- C1: models ----------


def _ev(i: str, source: str) -> Evidence:
    return Evidence(id=i, source=source, service=ROOT_CAUSE, text="x")


def test_rca_confident_needs_two_signal_sources_and_path():
    base = dict(incident_id="inc-1", mode="replay", root_cause=ROOT_CAUSE, confidence="medium")
    with pytest.raises(ValidationError, match="≥ 2 nguồn"):
        RCAResult(**base, evidence=[_ev("m-1", "metrics"), _ev("g-1", "topology")], propagation_path=[ROOT_CAUSE])
    with pytest.raises(ValidationError, match="propagation_path"):
        RCAResult(**base, evidence=[_ev("m-1", "metrics"), _ev("l-1", "logs")])
    ok = RCAResult(**base, evidence=[_ev("m-1", "metrics"), _ev("l-1", "logs")], propagation_path=[ROOT_CAUSE])
    assert not ok.is_uncertain


def test_rca_uncertain_needs_reason():
    with pytest.raises(ValidationError):
        RCAResult(incident_id="inc-1", mode="live")
    assert RCAResult(incident_id="inc-1", mode="live", uncertain_reason="no_consensus").is_uncertain


def test_run_result_consistency():
    with pytest.raises(ValidationError, match="ranking"):
        RunResult(root_cause="a", ranking=["b", "a"])
    with pytest.raises(ValidationError, match="propagation_path"):
        RunResult(root_cause="a", ranking=["a"], propagation_path=["b", "a"])
    with pytest.raises(ValidationError):
        RunResult(fault_type="oom")  # ngoài tập FaultType


def test_run_result_has_no_confidence_field():
    """Confidence do luật trong code quyết định, LLM không được tự khai."""
    assert "confidence" not in RunResult.model_fields


# ---------- C3: ledger ----------


def test_ledger_ids_dedup_and_resolve():
    led = EvidenceLedger()
    a = led.add("metrics", "latency x20", service="paymentservice")
    b = led.add("logs", "OOMKilled", service="paymentservice")
    again = led.add("metrics", "latency x20", service="paymentservice")
    assert (a.id, b.id, again.id) == ("m-1", "l-1", "m-1")
    found, missing = led.resolve(["l-1", "m-9", "m-1", "l-1"])
    assert [e.id for e in found] == ["l-1", "m-1"]
    assert missing == ["m-9"]
    assert "[l-1] (logs, paymentservice) OOMKilled" in led.render()


# ---------- C2: ranking ----------


def test_rank_suspects_contract():
    ds = FakeDataSource()
    window = ds.window()
    top = rank_suspects(ds, window, graph=build_service_graph(ds.topology(window)))
    assert 1 <= len(top) <= 5
    assert [s.rank for s in top] == list(range(1, len(top) + 1))
    assert all(top[i].score >= top[i + 1].score for i in range(len(top) - 1))
    assert top[0].service == ROOT_CAUSE  # BARO bắt bước nhảy của root cause
    assert top[0].first_anomaly_at is not None


# ---------- C4: diagnose ----------


@pytest.mark.asyncio
async def test_diagnose_stub_end_to_end():
    res = await diagnose(FakeDataSource(), incident_id="case-1", mode="replay")
    assert isinstance(res, RCAResult)
    assert res.confidence == "uncertain" and res.uncertain_reason == "not_implemented"
    assert res.ranking[0] == ROOT_CAUSE
    assert len(res.runs) == 1
    assert all(e.id.startswith("m-") for e in res.evidence)
    assert res.finished_at is not None and res.elapsed_s >= 0


@pytest.mark.asyncio
async def test_diagnose_uses_injected_investigator_and_drops_unknown_ids():
    seen: list[InvestigationContext] = []

    async def investigator(ctx: InvestigationContext) -> RunResult:
        seen.append(ctx)
        log = ctx.ledger.add("logs", "OOMKilled x3", service=ROOT_CAUSE)
        met = ctx.ledger.add("metrics", "memory 95% [bất thường]", service=ROOT_CAUSE, ref={"tool": "metrics.resources"})
        return RunResult(
            ranking=[ROOT_CAUSE, "checkoutservice"],
            root_cause=ROOT_CAUSE,
            fault_type="mem",
            propagation_path=[ROOT_CAUSE, "checkoutservice", "frontend"],
            evidence_ids=["m-1", met.id, log.id, "t-99"],  # t-99 bịa; m-1 = dòng xếp hạng, không tính nguồn
            cost_usd=0.02,
        )

    res = await diagnose(
        FakeDataSource(), incident_id="case-1", mode="replay", config=DiagnoseConfig(), investigator=investigator
    )
    assert len(seen) == 1 and len(seen[0].top5) >= 1
    ids = [e.id for e in res.evidence]
    assert ids[0] == "m-1" and ids[-1] == "l-1" and len(ids) == 3 and "t-99" not in ids
    assert res.root_cause == ROOT_CAUSE and res.cost_usd == 0.02


@pytest.mark.asyncio
async def test_diagnose_datasource_error_is_uncertain():
    class Broken(FakeDataSource):
        def topology(self, window):
            raise RuntimeError("prometheus down")

    res = await diagnose(Broken(), incident_id="inc-1", mode="live")
    assert res.uncertain_reason == "error"


# ---------- chỉ đọc ----------

READ_ONLY_METHODS = {"window", "metrics", "topology", "logs", "traces"}


def test_datasource_protocol_is_read_only():
    """Agent đọc dữ liệu qua DataSource; Protocol không được có method ghi."""
    methods = {n for n, _ in inspect.getmembers(DataSource, inspect.isfunction) if not n.startswith("_")}
    assert methods == READ_ONLY_METHODS


def test_fake_datasource_satisfies_protocol():
    assert isinstance(FakeDataSource(), DataSource)
