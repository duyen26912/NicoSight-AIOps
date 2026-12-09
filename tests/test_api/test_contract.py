"""Contract API MVP (MVP-02): endpoint đủ trên OpenAPI, lỗi đúng dạng chung, mock FE khớp schema."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from src.api.deps import current_user
from src.main import app
from src.models.agent_trace import AgentStep, AgentTrace
from src.models.audit import AuditLog, verify_chain
from src.models.auth import User
from src.models.chaos import CHAOS_SCENARIOS, ChaosStatus
from src.models.context import Change, ImpactSeries, IncidentContext, SourceCoverage
from src.models.evaluation import (
    AgentQuality,
    BaselineComparison,
    BenchRun,
    DatasetScore,
    EvalSummary,
    LevelScore,
    PairedComparison,
    PairedLevel,
    TrackMetric,
    TrackSection,
)
from src.models.finops import (
    BudgetStatus,
    DayUsage,
    Distribution,
    FinOpsSummary,
    IncidentCost,
    UsageGroup,
    UsageTotals,
    UserChatCost,
)
from src.models.incident import Alert, Incident, IncidentDetail, IncidentListItem
from src.models.knowledge import (
    KnowledgeSummary,
    PostMortemMemoryItem,
    PostMortemMemoryPage,
    RejectionMemoryItem,
    RejectionPage,
    Retraction,
    RetractRequest,
    RunbookDetail,
    RunbookSection,
    RunbookSectionRef,
    RunbookSummary,
    SourceStats,
    TrainBucket,
)
from src.models.postmortem import (
    PostMortem,
    PostMortemMemory,
    PostMortemReview,
    PostMortemSections,
    PostMortemUpdate,
    ReviewRequest,
)
from src.models.proposal import BlastRadius, DryRunResult, Proposal, ProposalCreate, Recheck
from src.models.rca import (
    DroppedEvidence,
    Evidence,
    NoAction,
    PathEdge,
    RCAResult,
    Recommendation,
    Suspect,
    Verification,
)
from src.models.schemas import ChatIncidentRef, ChatRequest

ROOT = Path(__file__).resolve().parents[2]
MOCKS = ROOT / "web" / "lib" / "mocks"
SRE, LEAD = User(username="sre1", role="sre"), User(username="lead1", role="lead")

MVP_ENDPOINTS = {
    ("post", "/api/v1/auth/login"),
    ("post", "/api/v1/auth/logout"),
    ("get", "/api/v1/auth/me"),
    ("get", "/api/v1/auth/demo-login"),
    ("post", "/api/v1/auth/demo-login"),
    ("post", "/api/v1/auth/switch"),  # G6-28
    ("post", "/api/v1/alerts/alertmanager"),
    ("post", "/api/v1/alerts/pagerduty"),
    ("get", "/api/v1/incidents"),
    ("get", "/api/v1/incidents/{incident_id}"),
    ("post", "/api/v1/incidents/{incident_id}/diagnose"),
    ("get", "/api/v1/incidents/{incident_id}/postmortem"),
    ("put", "/api/v1/incidents/{incident_id}/postmortem"),
    ("post", "/api/v1/incidents/{incident_id}/postmortem/review"),  # G6-9
    ("post", "/api/v1/incidents/{incident_id}/proposals"),
    ("get", "/api/v1/proposals/{proposal_id}"),
    ("get", "/api/v1/incidents/{incident_id}/context"),
    ("get", "/api/v1/incidents/{incident_id}/trace"),
    ("post", "/api/v1/proposals/{proposal_id}/submit"),
    ("post", "/api/v1/proposals/{proposal_id}/approve"),
    ("post", "/api/v1/proposals/{proposal_id}/reject"),
    ("get", "/api/v1/audit"),
    ("get", "/api/v1/chaos"),
    ("get", "/api/v1/chaos/scenarios"),
    ("post", "/api/v1/chaos"),
    ("post", "/api/v1/chaos/reset"),
    ("get", "/api/v1/finops/summary"),
    ("get", "/api/v1/eval/summary"),
}


@pytest.fixture
async def api():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


def test_openapi_lists_every_mvp_endpoint():
    paths = app.openapi()["paths"]
    have = {(m, p) for p, ops in paths.items() for m in ops}
    assert MVP_ENDPOINTS <= have, MVP_ENDPOINTS - have


# Mọi endpoint MVP đã hiện thực (MVP-04 là stub 501 cuối cùng); `not_implemented` giữ cho ticket sau.
async def test_diagnose_is_implemented_and_sre_only(api):
    app.dependency_overrides[current_user] = lambda: LEAD
    try:
        r = await api.post("/api/v1/incidents/inc-x/diagnose")
    finally:
        app.dependency_overrides.pop(current_user, None)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "ROLE_FORBIDDEN"


async def test_not_found_and_validation_use_error_shape(api):
    app.dependency_overrides[current_user] = lambda: LEAD
    try:
        r = await api.get("/api/v1/incidents/khong-co")
        assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
        r = await api.post("/api/v1/proposals/p_x/reject", json={})
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "reason" in r.json()["error"]["message"]

    app.dependency_overrides[current_user] = lambda: SRE
    try:
        r = await api.post("/api/v1/chaos", json={"scenario": "xoa-namespace"})
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    "body",
    [
        {"action": "scale", "target": "paymentservice"},  # thiếu replicas
        {"action": "scale", "target": "paymentservice", "replicas": 4},  # quá 3
        {"action": "scale", "target": "paymentservice", "replicas": 0},
        {"action": "rollout_restart", "target": "paymentservice", "replicas": 2},
        {"action": "rollout_undo", "target": "paymentservice", "replicas": 2},  # undo không nhận replicas
        {"action": "rollout_restart", "target": "paymentservice", "pod": "paymentservice-abc-12345"},  # pod chỉ với delete_pod
    ],
)
async def test_proposal_create_rejects_out_of_allowlist_shape(api, body):
    app.dependency_overrides[current_user] = lambda: SRE
    try:
        r = await api.post("/api/v1/incidents/inc-x/proposals", json=body)
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_chaos_scenarios_match_manifests(api):
    r = await api.get("/api/v1/chaos/scenarios")
    assert r.status_code == 200
    ids = [s["id"] for s in r.json()]
    assert len(ids) == len(set(ids)) == 8
    manifests = {p.stem for p in (ROOT / "infra" / "manifests" / "chaos-examples").glob("*.yaml")}
    assert {s["id"] for s in r.json() if s["kind"] == "chaos_mesh"} == manifests  # 7 kịch bản Chaos Mesh
    from src.services.chaos import DEPLOY_FAULTS  # G5-26.3: kịch bản deploy lỗi có đặc tả trong code

    assert {s["id"] for s in r.json() if s["kind"] == "deploy"} == set(DEPLOY_FAULTS)


async def test_incident_list_filters_by_workflow_status(api):
    app.dependency_overrides[current_user] = lambda: SRE
    try:
        r = await api.get("/api/v1/incidents?status=awaiting_approval&severity=critical&service=paymentservice")
        assert r.status_code == 200 and r.json() == []
        r = await api.get("/api/v1/incidents?status=open")  # trạng thái cũ, không còn trong contract
        assert r.status_code == 422
    finally:
        app.dependency_overrides.pop(current_user, None)


# ---------------- mock cho dashboard ----------------
def test_committed_mocks_match_generator():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "gen_api_mocks.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def _load(name: str):
    return json.loads((MOCKS / f"{name}.json").read_text(encoding="utf-8"))


def test_mocks_validate_against_models():
    for name in ("awaiting_approval", "draft_proposal", "uncertain", "resolved"):
        IncidentDetail.model_validate(_load(f"incident.{name}"))
    for inc in _load("incidents"):
        Incident.model_validate(inc)
    User.model_validate(_load("me.sre1"))
    ChaosStatus.model_validate(_load("chaos.status"))
    log = AuditLog.model_validate(_load("audit"))
    assert log.chain_ok and verify_chain(sorted(log.items, key=lambda r: r.id)) is None

    inc_log = AuditLog.model_validate(_load("audit.incident.resolved"))  # G5-04
    assert inc_log.chain_ok and verify_chain(sorted(inc_log.items, key=lambda r: r.id)) is None
    assert {"incident.view", "proposal.approve", "executor.run"} <= {r.action for r in inc_log.items}
    draft, saved = PostMortem.model_validate(_load("postmortem.draft")), PostMortem.model_validate(_load("postmortem.saved"))
    assert (draft.status, draft.revision, saved.status, saved.revision) == ("draft", 0, "saved", 1)
    ctx = IncidentContext.model_validate(_load("context.awaiting_approval"))  # G5-22
    assert ctx.impact and ctx.impact[0].level >= 1 and ctx.changes and all(c.ok for c in ctx.coverage)
    finops = FinOpsSummary.model_validate(_load("finops.summary"))  # G5-02
    assert len(finops.by_day) == finops.days == 7 and finops.top_incidents and finops.chat_by_user

    trace = AgentTrace.model_validate(_load("trace.awaiting_approval"))  # G5-30
    seqs = {s.seq for s in trace.steps}
    assert trace.status == "done" and all(s.parent_seq is None or s.parent_seq in seqs for s in trace.steps)
    assert {"ranking", "llm", "checklist", "grounding", "propose"} <= {s.name for s in trace.steps}
    assert AgentTrace.model_validate(_load("trace.empty")).steps == []

    pending = IncidentDetail.model_validate(_load("incident.awaiting_approval"))
    assert pending.proposals[0].status == "pending" and pending.proposals[0].requester == "sre1"
    assert IncidentDetail.model_validate(_load("incident.draft_proposal")).proposals[0].status == "draft"


def test_audit_chain_detects_tampering():
    log = AuditLog.model_validate(_load("audit"))
    records = sorted(log.items, key=lambda r: r.id)
    blocked = next(i for i, r in enumerate(records) if r.outcome == "blocked")
    records[blocked] = records[blocked].model_copy(update={"outcome": "ok"})  # che lần SRE tự approve bị chặn
    assert verify_chain(records) == records[blocked].id


# ---------------- types.ts không lệch model ----------------
TS_TO_MODEL = {
    "Alert": Alert,
    "Incident": Incident,
    "IncidentDetail": IncidentDetail,
    "Suspect": Suspect,
    "Evidence": Evidence,
    "RCAResult": RCAResult,
    "Verification": Verification,  # G6-17
    "DroppedEvidence": DroppedEvidence,
    "PathEdge": PathEdge,
    "Recommendation": Recommendation,
    "NoAction": NoAction,
    "ProposalCreate": ProposalCreate,
    "Proposal": Proposal,
    "BlastRadius": BlastRadius,
    "DryRunResult": DryRunResult,  # G6-17
    "Recheck": Recheck,  # G6-17
    "User": User,
    "KnowledgeSummary": KnowledgeSummary,
    "SourceStats": SourceStats,
    "TrainBucket": TrainBucket,
    "RejectionMemoryItem": RejectionMemoryItem,
    "RejectionPage": RejectionPage,
    "PostMortemMemoryItem": PostMortemMemoryItem,
    "PostMortemMemoryPage": PostMortemMemoryPage,
    "PostMortemMemory": PostMortemMemory,
    "Retraction": Retraction,
    "RetractRequest": RetractRequest,
    "RunbookSummary": RunbookSummary,
    "RunbookSectionRef": RunbookSectionRef,
    "RunbookSection": RunbookSection,
    "RunbookDetail": RunbookDetail,
    "PostMortem": PostMortem,
    "PostMortemReview": PostMortemReview,
    "ReviewRequest": ReviewRequest,
    "IncidentListItem": IncidentListItem,
    "PostMortemSections": PostMortemSections,
    "PostMortemUpdate": PostMortemUpdate,
    "FinOpsSummary": FinOpsSummary,
    "EvalSummary": EvalSummary,
    "BenchRun": BenchRun,
    "LevelScore": LevelScore,
    "DatasetScore": DatasetScore,
    "AgentQuality": AgentQuality,
    "BaselineComparison": BaselineComparison,
    "TrackMetric": TrackMetric,
    "TrackSection": TrackSection,
    "PairedLevel": PairedLevel,
    "PairedComparison": PairedComparison,
    "UsageTotals": UsageTotals,
    "UsageGroup": UsageGroup,
    "DayUsage": DayUsage,
    "Distribution": Distribution,
    "IncidentCost": IncidentCost,
    "UserChatCost": UserChatCost,
    "BudgetStatus": BudgetStatus,
    "IncidentContext": IncidentContext,
    "ImpactSeries": ImpactSeries,
    "Change": Change,
    "SourceCoverage": SourceCoverage,
    "ChatRequest": ChatRequest,
    "ChatIncidentRef": ChatIncidentRef,
    "AgentTrace": AgentTrace,
    "AgentStep": AgentStep,
}


def _ts_fields(src: str, name: str) -> set[str]:
    m = re.search(rf"export interface {name}(?: extends (\w+))? \{{(.*?)\n\}}", src, re.S)
    assert m, f"không thấy interface {name} trong types.ts"
    own = set(re.findall(r"^\s+(\w+)\??:", m.group(2), re.M))
    return own | (_ts_fields(src, m.group(1)) if m.group(1) else set())


@pytest.mark.parametrize("ts_name", sorted(TS_TO_MODEL))
def test_types_ts_mirrors_pydantic(ts_name):
    src = (ROOT / "web" / "lib" / "types.ts").read_text(encoding="utf-8")
    assert _ts_fields(src, ts_name) == set(TS_TO_MODEL[ts_name].model_fields), ts_name


def test_every_chaos_scenario_has_a_fault_type_the_scorer_knows():
    assert all(s.fault_type in {"cpu", "mem", "delay", "loss", "pod_failure"} for s in CHAOS_SCENARIOS)


# ---------------- allowlist một nguồn (G4-16) ----------------
def _ts_string_list(text: str) -> list[str]:
    return re.findall(r'"([\w-]+)"', text)


def test_allowlist_single_source():
    """Allowlist chỉ khai ở src/models/proposal.py; policy, executor import từ đó; FE mirror phải khớp."""
    from src.hitl import executor, policy
    from src.models import proposal

    assert policy.ALLOWED_ACTIONS is proposal.ALLOWED_ACTIONS and executor.ALLOWED_ACTIONS is proposal.ALLOWED_ACTIONS

    types_ts = (ROOT / "web" / "lib" / "types.ts").read_text(encoding="utf-8")
    union = re.search(r"export type ProposalAction = ([^;]+);", types_ts).group(1)
    assert set(_ts_string_list(union)) == proposal.ALLOWED_ACTIONS

    pre = (ROOT / "web" / "app" / "incidents" / "[id]" / "prechecks.ts").read_text(encoding="utf-8")
    actions = re.search(r"export const ALLOWED_ACTIONS[^=]*= \[([^\]]*)\]", pre).group(1)
    assert set(_ts_string_list(actions)) == proposal.ALLOWED_ACTIONS
    block = re.search(r"export const PROTECTED_TARGETS[^=]*= \{(.*?)\n\};", pre, re.S).group(1)
    ts_protected = {
        m.group(1): frozenset(_ts_string_list(m.group(2)))
        for m in re.finditer(r'^\s*"?([\w-]+)"?: \[([^\]]*)\]', block, re.M)
    }
    # Mirror theo profile mặc định online-boutique (G4-20); backend vẫn là nơi quyết định với profile khác.
    assert ts_protected == proposal.protected_targets()
