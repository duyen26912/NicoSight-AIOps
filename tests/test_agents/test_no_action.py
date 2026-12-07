"""G5-19: kết luận chắc nhưng không có thao tác an toàn → `no_action` (không phải null / proposal)."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from src.agents.diagnose import DiagnoseConfig, InvestigationContext, _decide_action, diagnose
from src.agents.investigator import parse_run
from src.evidence.topology import ServiceGraph
from src.models.rca import Evidence, NoAction, RCAResult, Recommendation, RunResult
from tests.fixtures.fake_datasource import ROOT_CAUSE, FakeDataSource

NETWORK = NoAction(reason="network_path", explanation="Độ trễ trên đường mạng, restart không sửa được.",
                   suggested_steps=["Kiểm tra NetworkPolicy"], handoff="team network")
EV = [Evidence(id="m-1", source="metrics", service="a", text="x"), Evidence(id="t-1", source="traces", service="a", text="y")]


def _rca(**kw) -> RCAResult:
    base = dict(incident_id="inc-1", mode="live", root_cause="a", confidence="high", evidence=EV, propagation_path=["a"])
    return RCAResult(**(base | kw))


# ---------------- contract ----------------
def test_confident_rca_carries_no_action():
    assert _rca(no_action=NETWORK).no_action.reason == "network_path"


def test_no_action_and_recommendation_are_exclusive():
    with pytest.raises(ValidationError, match="cả recommendation và no_action"):
        _rca(no_action=NETWORK, recommendation=Recommendation(action="rollout_restart", target="a"))


def test_uncertain_has_no_no_action():
    with pytest.raises(ValidationError, match="uncertain thì không có no_action"):
        RCAResult(incident_id="i", mode="live", uncertain_reason="timeout", no_action=NETWORK)


def test_rca_saved_before_g5_19_still_loads():
    old = _rca().model_dump(mode="json")
    old.pop("no_action")
    assert RCAResult.model_validate(old).no_action is None


@pytest.mark.parametrize("steps", [["x" * 201], ["  "], ["a"] * 6])
def test_suggested_steps_bounded(steps):
    with pytest.raises(ValidationError):
        NoAction(reason="no_safe_action", explanation="e", suggested_steps=steps)


# ---------------- parse output LLM ----------------
def _llm(**kw) -> str:
    return json.dumps({"ranking": ["a"], "root_cause": "a", "fault_type": "delay", "propagation_path": ["a"],
                       "evidence_ids": ["m-1"], "summary": "s"} | kw)


def test_parse_no_action_marks_source_agent():
    run = parse_run(_llm(recommendation=None, no_action={"reason": "network_path", "explanation": "mạng",
                                                         "suggested_steps": ["b1"], "handoff": None,
                                                         "source": "system"}))
    assert run.no_action.reason == "network_path" and run.no_action.source == "agent"


def test_parse_both_keeps_recommendation():
    run = parse_run(_llm(recommendation={"action": "rollout_restart", "target": "a", "replicas": None},
                         no_action={"reason": "network_path", "explanation": "mạng"}))
    assert run.recommendation is not None and run.no_action is None


@pytest.mark.parametrize("bad", [{"reason": "khác", "explanation": "x"}, {"reason": "network_path"}, "chuỗi"])
def test_parse_invalid_no_action_is_dropped_not_fatal(bad):
    run = parse_run(_llm(no_action=bad))
    assert run.root_cause == "a" and run.no_action is None


def test_parse_no_conclusion_drops_no_action():
    run = parse_run(_llm(root_cause=None, no_action={"reason": "network_path", "explanation": "mạng"}))
    assert run.no_action is None


# ---------------- _decide_action (code, không LLM) ----------------
GRAPH = ServiceGraph(nodes={"frontend", "cartservice", "redis-cart"})


def _run(rec=None, no_action=None) -> RunResult:
    return RunResult(ranking=["cartservice"], root_cause="cartservice", recommendation=rec, no_action=no_action)


def test_decide_keeps_valid_recommendation_and_drops_llm_no_action():
    rec = Recommendation(action="rollout_restart", target="cartservice")
    assert _decide_action(_run(rec, NETWORK), GRAPH, []) == (rec, None)


def test_decide_protected_target_becomes_system_no_action():
    rec, na = _decide_action(_run(Recommendation(action="scale", target="redis-cart", replicas=2)), GRAPH, [])
    assert rec is None and (na.reason, na.source) == ("protected_target", "system")
    assert "redis-cart" in na.explanation


def test_decide_unknown_target_becomes_no_safe_action():
    rec, na = _decide_action(_run(Recommendation(action="rollout_restart", target="kube-apiserver")), GRAPH, [])
    assert rec is None and (na.reason, na.source) == ("no_safe_action", "system")


def test_decide_uses_llm_no_action():
    assert _decide_action(_run(no_action=NETWORK), GRAPH, [])[1].reason == "network_path"


def test_decide_fills_default_when_llm_gives_neither():
    rec, na = _decide_action(_run(), GRAPH, [])
    assert rec is None and (na.reason, na.source) == ("no_safe_action", "system")


# ---------------- qua graph ----------------
def _investigator(**kw):
    async def investigator(ctx: InvestigationContext) -> RunResult:
        log = ctx.ledger.add("logs", "timeout gọi tới service", service=ROOT_CAUSE)
        met = ctx.ledger.add("metrics", "latency p99 1.2s [bất thường]", service=ROOT_CAUSE,
                             ref={"tool": "metrics.golden"})
        return RunResult(ranking=[ROOT_CAUSE], root_cause=ROOT_CAUSE, fault_type="delay",
                         propagation_path=[ROOT_CAUSE, "checkoutservice", "frontend"],
                         evidence_ids=["m-1", met.id, log.id], **kw)
    return investigator


@pytest.mark.parametrize(("mode", "expected"), [("live", "network_path"), ("replay", None)])
async def test_no_action_only_in_live(mode, expected):
    rca = await diagnose(FakeDataSource(), incident_id="case-1", mode=mode, config=DiagnoseConfig(),
                         investigator=_investigator(no_action=NETWORK))
    assert rca.confidence != "uncertain"
    assert (rca.no_action.reason if rca.no_action else None) == expected
    assert rca.recommendation is None
    assert (rca.runs[0].no_action is not None) is (mode == "live")  # replay: bỏ cả bản thô trong runs


async def test_live_confident_without_anything_gets_default_no_action():
    rca = await diagnose(FakeDataSource(), incident_id="inc-1", mode="live", config=DiagnoseConfig(),
                         investigator=_investigator())
    assert rca.confidence != "uncertain" and rca.no_action.reason == "no_safe_action"


# ---------------- nơi đọc RCA: post-mortem, tool chat ----------------
def _incident_with_no_action():
    from src.models.incident import Alert
    from src.services.incident_service import IncidentService

    svc = IncidentService()
    inc = svc.ingest(Alert(source="alertmanager", dedup_key="fp", name="HighLatency", service="a")).incident
    gen = svc.start_diagnosis(inc.id, "auto").generation
    svc.finish_diagnosis(inc.id, gen, _rca(incident_id=inc.id, no_action=NETWORK))
    return svc, inc.id


def test_postmortem_remediation_mentions_no_action():
    from src.services.postmortem import build_sections

    svc, inc_id = _incident_with_no_action()
    text = build_sections(svc.get_incident(inc_id), []).remediation
    assert "Không có thao tác an toàn" in text and "network_path" in text
    assert "Kiểm tra NetworkPolicy" in text and "team network" in text


def test_chat_get_incident_mentions_no_action():
    from src.agents.tools.chat_aiops import _get_incident
    from src.agents.tools.chat_tools import ChatContext
    from src.config import Settings

    svc, inc_id = _incident_with_no_action()
    ctx = ChatContext(settings=Settings(_env_file=None), incidents_factory=lambda: svc,
                      proposals_factory=lambda: type("P", (), {"list_for_incident": lambda self, i: []})())
    out = _get_incident(ctx, inc_id)
    assert "Không có thao tác an toàn (network_path, agent)" in out and "chuyển cho team network" in out
