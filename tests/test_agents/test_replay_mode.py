"""G3-15: diagnose() chạy qua ReplayDataSource, dừng sau kết luận (PRD Hình 5 bước 6), không đề xuất."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from src.agents.diagnose import DiagnoseConfig, InvestigationContext, diagnose
from src.datasources.replay import ReplayDataSource
from src.evidence.ranking import rank_suspects
from src.models.rca import RCAResult, RunResult
from tests.fixtures.fake_datasource import ROOT_CAUSE, FakeDataSource
from tests.fixtures.rcaeval_case import ROOT, make_case


@pytest.mark.asyncio
async def test_replay_diagnose_mock_returns_valid_rca(tmp_path):
    ds = ReplayDataSource.load(make_case(tmp_path))
    rca = await diagnose(ds, incident_id=ds.case_id, mode="replay", config=DiagnoseConfig(model="mock"))
    assert isinstance(rca, RCAResult) and rca.mode == "replay" and rca.recommendation is None
    assert rca.top5 and rca.top5[0].service == ROOT


def test_ranking_uses_alert_time_when_present(tmp_path):
    ds = ReplayDataSource.load(make_case(tmp_path))
    with patch("src.evidence.ranking.detect_change_point") as cp:
        top = rank_suspects(ds, ds.window())
    cp.assert_not_called()
    assert top[0].service == ROOT


def _confident_with_recommendation():
    async def investigator(ctx: InvestigationContext) -> RunResult:
        log = ctx.ledger.add("logs", "OOMKilled x3", service=ROOT_CAUSE)
        met = ctx.ledger.add("metrics", "memory 95% [bất thường]", service=ROOT_CAUSE, ref={"tool": "metrics.resources"})
        return RunResult(
            ranking=[ROOT_CAUSE, "checkoutservice"],
            root_cause=ROOT_CAUSE,
            fault_type="mem",
            propagation_path=[ROOT_CAUSE, "checkoutservice", "frontend"],
            evidence_ids=["m-1", met.id, log.id],  # m-1 = dòng xếp hạng: không tính nguồn (G6-17)
            recommendation={"action": "rollout_restart", "target": ROOT_CAUSE, "replicas": None,
                            "rationale": "giải phóng memory"},
        )
    return investigator


@pytest.mark.asyncio
@pytest.mark.parametrize(("mode", "has_recommendation"), [("replay", False), ("live", True)])
async def test_recommendation_only_in_live(mode, has_recommendation):
    rca = await diagnose(FakeDataSource(), incident_id="case-1", mode=mode, config=DiagnoseConfig(),
                         investigator=_confident_with_recommendation())
    assert rca.root_cause == ROOT_CAUSE and rca.confidence != "uncertain"
    assert (rca.recommendation is not None) is has_recommendation
    assert (rca.runs[0].recommendation is not None) is has_recommendation  # replay: không còn gợi ý thô trong runs
