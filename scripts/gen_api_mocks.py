"""Sinh JSON mẫu cho dashboard (web/lib/mocks/) từ chính model Pydantic của contract MVP-02.

Vì sao sinh bằng code: mock luôn qua validate của backend, đổi schema là thấy ngay
(tests/test_api/test_contract.py so file đã commit với bản sinh lại).

    python scripts/gen_api_mocks.py          # ghi lại web/lib/mocks/*.json
    python scripts/gen_api_mocks.py --check  # exit 1 nếu file đã commit lệch schema
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.hitl.executor import pod_gone_message  # noqa: E402
from src.models.agent_trace import AgentStep, AgentTrace  # noqa: E402
from src.models.audit import GENESIS_HASH, AuditLog, AuditRecord, record_hash  # noqa: E402
from src.models.auth import DemoLoginInfo, TurnstileInfo, User  # noqa: E402
from src.models.chaos import CHAOS_SCENARIOS, ChaosRun, ChaosStatus  # noqa: E402
from src.models.context import Change, IncidentContext, SourceCoverage  # noqa: E402
from src.models.evaluation import EvalSummary  # noqa: E402
from src.models.finops import FinOpsSummary  # noqa: E402
from src.models.incident import Alert, IncidentDetail, IncidentListItem, TimelineEvent  # noqa: E402
from src.models.knowledge import (  # noqa: E402
    KnowledgeSummary,
    PostMortemMemoryPage,
    RejectionMemoryItem,
    RejectionPage,
    Retraction,
    SourceStats,
    TrainBucket,
)
from src.models.postmortem import (  # noqa: E402
    PostMortem,
    PostMortemMemory,
    PostMortemReview,
    PostMortemSections,
    render_markdown,
)
from src.models.proposal import BlastRadius, DryRunResult, Proposal, Recheck  # noqa: E402
from src.models.rca import (  # noqa: E402
    ChangeNote,
    Citation,
    DroppedEvidence,
    Evidence,
    NoAction,
    PathEdge,
    RCAResult,
    Recommendation,
    RuledOut,
    RunResult,
    Suspect,
    Verification,
    signal_source,
)
from src.models.schemas import ChatSessionDetail, ChatSessionSummary, ChatTurn  # noqa: E402
from src.services.agent_trace import stage_of  # noqa: E402
from src.services.llm_usage import UsageEvent, summarize  # noqa: E402
from src.services.postmortem import (  # noqa: E402
    build_sections,
    derive_review_status,
    postmortem_requirement,
    suggest_memory,
)

MOCK_DIR = ROOT / "web" / "lib" / "mocks"
T0 = datetime(2026, 11, 20, 2, 0, tzinfo=UTC)  # mốc giả cố định để file sinh ra ổn định


def t(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def alert(i: str, name: str, service: str, severity: str, signal: str, at: float, inc: str, status="firing") -> Alert:
    return Alert(
        id=f"al_{i}", source="alertmanager", dedup_key=f"fp{i}", status=status, service=service, name=name,
        severity=severity, signal=signal, summary=f"{name} trên {service}", starts_at=t(at), received_at=t(at + 0.2),
        ends_at=t(at + 9) if status == "resolved" else None,
        labels={"alertname": name, "service": service, "severity": severity, "namespace": "boutique"}, incident_id=inc,
        # G6-17: generatorURL như Alertmanager gửi (host nội bộ cluster); web chỉ lấy g0.expr
        generator_url="http://kps-prometheus.monitoring:9090/graph?g0.expr="
        + quote(f'ALERTS_FOR_STATE{{alertname="{name}",service="{service}"}} > 0') + "&g0.tab=1",
    )


def suspects(*pairs: tuple[str, float]) -> list[Suspect]:
    return [Suspect(service=s, score=sc, rank=i, first_anomaly_at=t(i * 0.5), per_method={"baro": sc})
            for i, (s, sc) in enumerate(pairs, start=1)]


# ---------------- incident 1: payment memory leak, chờ Team Lead duyệt ----------------
def incident_pending() -> IncidentDetail:
    inc_id = "inc-7f3a9c21d0"
    ev = [
        Evidence(id="m-1", source="metrics", service="paymentservice", observed_at=t(-3),
                 text="container_memory_working_set_bytes tăng đều ~30MB/phút, chạm 97% limit 128Mi lúc 02:00",
                 ref={"tool": "prometheus.query", "query": "container_memory_working_set_bytes{pod=~\"paymentservice.*\"}"}),
        Evidence(id="l-1", source="logs", service="paymentservice", observed_at=t(1),
                 text="Pod paymentservice-6d9f restart 2 lần, lý do OOMKilled",
                 ref={"tool": "k8s.pods", "pod": "paymentservice-6d9f7b8c4-x2k9p",
                      # G6-17 (F): ảnh chụp lúc chẩn đoán (collect._pod_snapshot)
                      "snapshot": {"phase": "Running", "ready": False, "restarts": 2, "waiting_reason": "CrashLoopBackOff",
                                   "last_terminated_reason": "OOMKilled", "last_terminated_at": t(1).isoformat(),
                                   "created_at": t(-60 * 24).isoformat(), "started_at": t(1.5).isoformat()}}),
        Evidence(id="l-2", source="logs", service="paymentservice", observed_at=t(0.5),
                 text="paymentservice: 3/180 dòng log lỗi; ví dụ: FATAL ERROR: Reached heap limit Allocation failed",
                 ref={"tool": "k8s.logs", "pods": ["paymentservice-6d9f7b8c4-x2k9p"], "since": t(-30).isoformat(),
                      "scanned": 180, "lines": [
                          {"at": t(0.9).isoformat(), "pod": "paymentservice-6d9f7b8c4-x2k9p", "previous": True,
                           "line": "FATAL ERROR: Reached heap limit Allocation failed - JavaScript heap out of memory"},
                          {"at": t(0.7).isoformat(), "pod": "paymentservice-6d9f7b8c4-x2k9p", "previous": True,
                           "line": "<--- Last few GCs ---> Mark-sweep 120.1 (128.0) -> 119.8 (128.0) MB"},
                          {"at": t(0.2).isoformat(), "pod": "paymentservice-6d9f7b8c4-x2k9p", "previous": True,
                           "line": "error: charge failed: request timed out after 5000ms"}]}),
        Evidence(id="t-1", source="traces", service="checkoutservice", observed_at=t(1.5),
                 text="12/40 span checkoutservice → paymentservice/Charge lỗi UNAVAILABLE",
                 ref={"tool": "jaeger.search", "service": "checkoutservice", "operation": "PaymentService/Charge"}),
        # G6-17: thay đổi trong cửa sổ (sổ change_events) agent đã trích, để UI hiện nhóm "Thay đổi" + badge ở Top-5
        Evidence(id="c-1", source="changes", service="paymentservice", observed_at=t(-8),
                 text="paymentservice: revision 4, đổi image v0.10.6 → v0.10.7 (nguồn k8s)",
                 ref={"tool": "change_log", "revision": "4", "ref": "Deployment/paymentservice"}),
    ]
    run = RunResult(
        ranking=["paymentservice", "checkoutservice", "frontend"], root_cause="paymentservice", fault_type="mem",
        propagation_path=["paymentservice", "checkoutservice", "frontend"], evidence_ids=["m-1", "l-1", "t-1", "c-1"],
        ruled_out=[RuledOut(service="checkoutservice", reason="Lỗi chỉ ở lời gọi tới payment, CPU/memory bình thường",
                            evidence_ids=["t-1"])],
        summary="paymentservice rò rỉ bộ nhớ tới OOMKilled [m-1, l-1] sau khi đổi image [c-1]; checkout lỗi khi gọi "
                "Charge [t-1].",
        references=["rb-02-memory-oom#phan-biet", "re1-ob-0002", "pm-inc-9a0b1c2d3e"],
        cost_usd=0.04, tokens=9800, iterations=1,
    )
    # Citation RAG (G4-08): chỉ những ID agent trích VÀ có trong kết quả tra cứu của lượt chạy (Verifier).
    cites = [
        Citation(source="runbook", ref="rb-02-memory-oom#phan-biet", title="Memory leak và OOMKilled · Phân biệt với lỗi giống",
                 excerpt="Pod failure: pod bị kill từ bên ngoài, lý do không phải OOMKilled, memory không tăng dần trước đó…",
                 location="knowledge/runbooks/rb-02-memory-oom.md", score=0.5712),
        Citation(source="train_incident", ref="re1-ob-0002", title="re1-ob-0002: mem tại productcatalogservice (Online Boutique)",
                 excerpt="## Dấu hiệu ở service gốc\n- memory: tăng rất mạnh (z=+99, ×45.36 so với nền)\n"
                         "- CPU: tăng rất mạnh (z=+99, ×7.38 so với nền)",
                 location="rcaeval:re1-ob/re1-ob-0002", score=0.9133),
        Citation(source="postmortem", ref="pm-inc-9a0b1c2d3e", title="Post-mortem inc-9a0b1c2d3e · cartservice",
                 excerpt="Ở incident trước, cartservice bị kill từ bên ngoài. Cách xử lý đã xác nhận: khởi động lại Deployment.",
                 location="incident:inc-9a0b1c2d3e"),
    ]
    rca = RCAResult(
        incident_id=inc_id, mode="live", root_cause="paymentservice", fault_type="mem", confidence="high",
        top5=suspects(("paymentservice", 0.91), ("checkoutservice", 0.42), ("frontend", 0.31),
                      ("currencyservice", 0.08), ("cartservice", 0.05)),
        ranking=run.ranking, evidence=ev, propagation_path=run.propagation_path, ruled_out=run.ruled_out,
        summary=run.summary, references=run.references, citations=cites, runs=[run], cost_usd=0.04, elapsed_s=48.2,
        # G6-17 (chủ đề B): Verifier giữ hết, đủ 3 nguồn, path khớp topology
        verification=Verification(grounded_ids=["m-1", "l-1", "t-1", "c-1"], ruled_out_grounded_ids=["t-1"],
                                  sources_counted=["logs", "metrics", "traces"], path_checked=True, path_valid=True),
        changes=[  # G6-17: classify_changes (code): thay đổi trên root cause đã trích, và thay đổi không liên quan
            ChangeNote(evidence_id="c-1", service="paymentservice", at=t(-8), source="k8s", relation="root_cause",
                       cited=True, text="paymentservice: revision 4, đổi image v0.10.6 → v0.10.7 (nguồn k8s)"),
            ChangeNote(evidence_id="c-2", service="frontend", at=t(-20), source="cicd", relation="not_involved",
                       text="frontend: cấu hình ENABLE_PROFILER đổi qua CD"),
        ],
        model="gpt-6-luna",
        recommendation=Recommendation(action="rollout_restart", target="paymentservice",
                                      rationale="Restart giải phóng bộ nhớ trong lúc tìm nguyên nhân rò rỉ"),
        started_at=t(1), finished_at=t(1.8),
    )
    proposal = Proposal(
        id="p_1a2b3c4d", incident_id=inc_id, action="rollout_restart", target="paymentservice", status="pending",
        created_by="agent", rationale="Restart giải phóng bộ nhớ, đưa payment về trạng thái phục vụ trong lúc tìm nguyên nhân rò rỉ",
        dry_run=DryRunResult(ok=True, output="deployment.apps/paymentservice restarted (server dry run)",
                             at=t(1.8), phase="create"),
        evidence_ids=["m-1", "l-1", "t-1", "c-1"], diagnosed_at=t(1.8),  # G6-17: căn cứ + lần chẩn đoán
        rollback="Không cần: restart không đổi spec; theo dõi rollout, lỗi thì escalate",
        blast_radius=BlastRadius(
            services=["checkoutservice", "frontend"], services_basis="topology live (trace) + 1 cạnh tĩnh của app profile",
            pods=1, disruption="none",
            disruption_basis="rollingUpdate maxSurge=1, maxUnavailable=0: pod mới Ready rồi pod cũ mới tắt (giả định "
                             "readinessProbe phản ánh đúng; request đang chạy trên pod cũ có thể bị cắt nếu app không tắt êm)",
            estimate_seconds=38, estimate_basis="median 3 lần restart paymentservice trước qua HITL", estimate_samples=3,
            computed_at=t(2.5),  # G6-17: tính lại lúc gửi duyệt
        ),
        requester="sre1", created_at=t(1.8), submitted_at=t(2.5), expires_at=t(17.5),
    )
    alerts = [
        alert("1", "MemoryNearLimit", "paymentservice", "warning", "saturation", -1, inc_id),
        alert("2", "ServiceErrorRateHigh", "checkoutservice", "critical", "errors", 0.5, inc_id),
        alert("3", "ServiceLatencyHigh", "frontend", "warning", "latency", 1, inc_id),
    ]
    return IncidentDetail(
        id=inc_id, status="awaiting_approval", severity="critical",
        services=["paymentservice", "checkoutservice", "frontend"], root_cause="paymentservice", confidence="high",
        alert_ids=[a.id for a in alerts], opened_at=t(-1), last_alert_at=t(1),
        commander="sre1", commander_since=t(2.5),  # G5-21: tự nhận IC khi gửi duyệt
        timeline=[
            TimelineEvent(at=t(-1), kind="incident_opened", message="Mở incident từ alertmanager: MemoryNearLimit"),
            TimelineEvent(at=t(-1), kind="alert_firing", message="[alertmanager] MemoryNearLimit paymentservice", alert_id="al_1"),
            TimelineEvent(at=t(0.5), kind="alert_firing", message="[alertmanager] ServiceErrorRateHigh checkoutservice", alert_id="al_2"),
            TimelineEvent(at=t(1), kind="alert_firing", message="[alertmanager] ServiceLatencyHigh frontend", alert_id="al_3"),
            TimelineEvent(at=t(1.8), kind="rca_completed", message="Root cause: paymentservice (mem), confidence high"),
            TimelineEvent(at=t(2.5), kind="commander_assigned", message="sre1 tự nhận Incident Commander khi gửi duyệt đề xuất"),
            TimelineEvent(at=t(2.5), kind="proposal_submitted", message="sre1 gửi duyệt rollout_restart paymentservice"),
        ],
        alerts=alerts, rca=rca, proposals=[proposal],
    )


# ---------------- incident 2: productcatalog delay, đề xuất còn draft (SRE chưa gửi) ----------------
def incident_draft() -> IncidentDetail:
    inc_id = "inc-2b8e44f1a7"
    ev = [
        Evidence(id="m-1", source="metrics", service="productcatalogservice", observed_at=t(30),
                 text="p95 latency phía caller tới productcatalogservice tăng từ 8ms lên 420ms",
                 ref={"tool": "prometheus.query", "query": "histogram_quantile(0.95, traces_span_metrics_duration_milliseconds_bucket)"}),
        Evidence(id="t-1", source="traces", service="productcatalogservice", observed_at=t(30.5),
                 text="Span ProductCatalogService/GetProduct ~410ms, bên trong service gần như không có xử lý",
                 ref={"tool": "jaeger.search", "service": "frontend", "operation": "ProductCatalogService/GetProduct"}),
    ]
    rca = RCAResult(
        incident_id=inc_id, mode="live", root_cause="productcatalogservice", fault_type="delay", confidence="medium",
        top5=suspects(("productcatalogservice", 0.77), ("frontend", 0.51), ("recommendationservice", 0.33),
                      ("checkoutservice", 0.12), ("adservice", 0.04)),
        ranking=["productcatalogservice", "frontend", "recommendationservice"], evidence=ev,
        propagation_path=["productcatalogservice", "frontend"],
        ruled_out=[RuledOut(service="recommendationservice", reason="Chậm chỉ vì gọi productcatalog", evidence_ids=["t-1"])],
        summary="Độ trễ mạng ở productcatalogservice làm chậm frontend và recommendation.",
        cost_usd=0.05, elapsed_s=61.0, model="gpt-6-luna", started_at=t(31), finished_at=t(32),
        trace_id="0f1e2d3c4b5a69788796a5b4c3d2e1f0",  # G3-14: link sang Langfuse (id giả)
        trace_url="https://jp.cloud.langfuse.com/project/demo/traces/0f1e2d3c4b5a69788796a5b4c3d2e1f0",
        recommendation=Recommendation(action="scale", target="productcatalogservice", replicas=2,
                                      rationale="Thêm replica giảm hàng đợi trong lúc độ trễ mạng còn kéo dài"),
    )
    proposal = Proposal(
        id="p_5e6f7a8b", incident_id=inc_id, action="scale", target="productcatalogservice", replicas=2,
        current_replicas=1, status="draft", created_by="agent",  # G6-17: đọc lúc tạo; previous_replicas ghi lúc chạy
        rationale="Thêm replica giảm hàng đợi trong lúc độ trễ mạng còn kéo dài",
        dry_run=DryRunResult(ok=True, output="deployment.apps/productcatalogservice scaled (server dry run)",
                             at=t(32), phase="create"),
        rollback="Scale productcatalogservice về 1 replica", created_at=t(32),
    )
    alerts = [alert("4", "ServiceLatencyHigh", "frontend", "warning", "latency", 30, inc_id)]
    return IncidentDetail(
        id=inc_id, status="awaiting_approval", severity="warning", services=["frontend"],
        root_cause="productcatalogservice", confidence="medium", alert_ids=["al_4"], opened_at=t(30), last_alert_at=t(30),
        timeline=[TimelineEvent(at=t(30), kind="incident_opened", message="Mở incident từ alertmanager: ServiceLatencyHigh")],
        alerts=alerts, rca=rca, proposals=[proposal],
    )


# ---------------- incident 3: uncertain, giao lại SRE ----------------
def incident_uncertain() -> IncidentDetail:
    inc_id = "inc-c41d0e9b52"
    rca = RCAResult(
        incident_id=inc_id, mode="live", confidence="uncertain", uncertain_reason="insufficient_sources",
        top5=suspects(("currencyservice", 0.38), ("frontend", 0.35), ("checkoutservice", 0.22)),
        ranking=["currencyservice", "frontend", "checkoutservice"],
        evidence=[Evidence(id="m-1", source="metrics", service="currencyservice", observed_at=t(60),
                           text="CPU currencyservice 92% throttled", ref={"tool": "prometheus.query"})],
        summary="Chỉ có bằng chứng metrics, traces của currency không nối được (Node.js không truyền trace context). "
                "Cần SRE kiểm tra thêm. (Verifier bỏ 1 evidence không có trong sổ: l-9) (Verifier bỏ 1 evidence ngoài "
                "cửa sổ của incident: t-3) (Verifier bỏ 1 ID ở lý do loại trừ không kiểm được: l-4)",
        ruled_out=[RuledOut(service="checkoutservice", reason="Không thấy log lỗi phía checkout", evidence_ids=[])],
        # G6-17: câu trả lời gốc của agent vẫn nằm trong runs[0] dù Verifier không chấp nhận (UI: "Agent nghiêng về …")
        runs=[RunResult(ranking=["currencyservice", "frontend", "checkoutservice"], root_cause="currencyservice",
                        fault_type="cpu", propagation_path=["currencyservice", "cartservice", "frontend"],
                        evidence_ids=["m-1", "t-3", "l-9"],
                        ruled_out=[RuledOut(service="checkoutservice", reason="Không thấy log lỗi phía checkout",
                                            evidence_ids=["l-4"])],
                        summary="currencyservice CPU throttled [m-1]; chưa có nguồn thứ hai.", tokens=12000,
                        iterations=2, cost_usd=0.06)],
        # G6-17 (chủ đề B): ID bịa bị gạch, ID ngoài cửa sổ, cạnh path không có trong topology, thiếu nguồn thứ hai
        verification=Verification(
            grounded_ids=["m-1"], sources_counted=["metrics"], path_checked=True, path_valid=False,
            dropped=[DroppedEvidence(id="t-3", reason="out_of_window", scope="conclusion"),
                     DroppedEvidence(id="l-9", reason="missing", scope="conclusion"),
                     DroppedEvidence(id="l-4", reason="missing", scope="ruled_out")],
            bad_edges=[PathEdge(caller="cartservice", callee="currencyservice")],
            rule_reason="insufficient_sources",
        ),
        cost_usd=0.06, elapsed_s=95.4, model="gpt-6-luna", started_at=t(61), finished_at=t(62.6),
    )
    alerts = [alert("5", "ServiceLatencyHigh", "frontend", "warning", "latency", 60, inc_id)]
    return IncidentDetail(
        id=inc_id, status="uncertain", severity="warning", services=["frontend"], root_cause=None, confidence="uncertain",
        alert_ids=["al_5"], opened_at=t(60), last_alert_at=t(60),
        timeline=[TimelineEvent(at=t(60), kind="incident_opened", message="Mở incident từ alertmanager: ServiceLatencyHigh")],
        alerts=alerts, rca=rca, proposals=[],
    )


# ---------------- incident 5 (G5-19): kết luận chắc, không có thao tác an toàn ----------------
def incident_no_action() -> IncidentDetail:
    """Phương án A: status vẫn `uncertain` (9 trạng thái PRD), `rca.no_action` cho biết vì sao không có đề xuất."""
    inc_id = "inc-5d7e9f1a3b"
    ev = [
        Evidence(id="m-1", source="metrics", service="productcatalogservice", observed_at=t(90),
                 text="Lời gọi frontend → productcatalogservice (đo phía frontend): p99 từ 9ms lên 450ms",
                 ref={"tool": "prometheus.query", "query": "aiops:service_latency_p99_seconds:2m"}),
        Evidence(id="t-1", source="traces", service="productcatalogservice", observed_at=t(90.5),
                 text="Span server ProductCatalogService/GetProduct vẫn ~2ms: thời gian mất trên đường mạng",
                 ref={"tool": "jaeger.search", "service": "productcatalogservice"}),
    ]
    rca = RCAResult(
        incident_id=inc_id, mode="live", root_cause="productcatalogservice", fault_type="delay", confidence="medium",
        top5=suspects(("productcatalogservice", 0.81), ("frontend", 0.47), ("checkoutservice", 0.30)),
        ranking=["productcatalogservice", "frontend", "checkoutservice"], evidence=ev,
        propagation_path=["productcatalogservice", "frontend"],
        summary="Độ trễ nằm trên đường mạng tới productcatalogservice; service tự xử lý vẫn nhanh.",
        cost_usd=0.04, elapsed_s=48.0, model="gpt-6-luna", started_at=t(91), finished_at=t(91.8),
        no_action=NoAction(
            reason="network_path", source="agent",
            explanation="Độ trễ nằm trên đường mạng tới productcatalogservice, không nằm trong tiến trình: restart, "
                        "scale hay xoá pod không sửa được vì pod mới vẫn đi qua cùng đường mạng.",
            suggested_steps=["Kiểm tra NetworkPolicy / thay đổi mạng gần đây trong namespace boutique",
                             "So sánh độ trễ các cạnh khác tới cùng node để khoanh vùng node / CNI",
                             "Hoàn tác thay đổi hạ tầng gần nhất nếu có"],
            handoff="team platform / network",
        ),
    )
    alerts = [alert("6", "ServiceLatencyP99High", "frontend", "critical", "latency", 90, inc_id)]
    return IncidentDetail(
        id=inc_id, status="uncertain", severity="critical", services=["frontend"],
        root_cause="productcatalogservice", confidence="medium", alert_ids=["al_6"], opened_at=t(90), last_alert_at=t(90),
        timeline=[
            TimelineEvent(at=t(90), kind="incident_opened", message="Mở incident từ alertmanager: ServiceLatencyP99High"),
            TimelineEvent(at=t(91.8), kind="diagnosis_finished",
                          message="Giao SRE: đã xác định nguyên nhân, không có thao tác an toàn (network_path)"),
        ],
        alerts=alerts, rca=rca, proposals=[],
    )


# ---------------- incident 4: đã xử lý xong ----------------
def incident_resolved() -> IncidentDetail:
    inc_id = "inc-9a0b1c2d3e"
    ev = [
        Evidence(id="m-1", source="metrics", service="cartservice", observed_at=t(-58),
                 text="kube_pod_container_status_restarts_total của cartservice tăng 1", ref={"tool": "prometheus.query"}),
        Evidence(id="l-1", source="logs", service="cartservice", observed_at=t(-58),
                 text="Event Killing pod cartservice-7c9d…", ref={"tool": "k8s.events"}),
    ]
    rca = RCAResult(
        incident_id=inc_id, mode="live", root_cause="cartservice", fault_type="pod_failure", confidence="high",
        top5=suspects(("cartservice", 0.88), ("frontend", 0.4)), ranking=["cartservice", "frontend"], evidence=ev,
        propagation_path=["cartservice", "frontend"], summary="Pod cartservice bị kill, frontend lỗi khi gọi giỏ hàng.",
        cost_usd=0.03, elapsed_s=40.0, model="gpt-6-luna", started_at=t(-57), finished_at=t(-56),
    )
    proposal = Proposal(
        id="p_9c0d1e2f", incident_id=inc_id, action="rollout_restart", target="cartservice", status="executed",
        created_by="agent", rationale="Đảm bảo pod mới khởi động sạch",
        dry_run=DryRunResult(ok=True, output="deployment.apps/cartservice restarted (server dry run)",
                             at=t(-54), phase="recheck"),
        rollback="Không cần: restart không đổi spec; theo dõi rollout, lỗi thì escalate",
        requester="sre2", approver="lead1", comment="OK", recheck=Recheck(policy="pass", dry_run="pass"),
        execution_output='deployment "cartservice" successfully rolled out',
        created_at=t(-56), submitted_at=t(-55), expires_at=t(-40), decided_at=t(-54), finished_at=t(-53),
    )
    alerts = [alert("6", "ServiceErrorRateHigh", "frontend", "critical", "errors", -59, inc_id, status="resolved")]
    return IncidentDetail(
        id=inc_id, status="resolved", severity="critical", services=["frontend"], root_cause="cartservice",
        confidence="high", alert_ids=["al_6"], opened_at=t(-59), last_alert_at=t(-59), resolved_at=t(-50),
        commander="sre2", commander_since=t(-55.4), review_status="in_review",  # G6-9: khớp postmortem.saved
        timeline=[TimelineEvent(at=t(-59), kind="incident_opened", message="Mở incident từ alertmanager: ServiceErrorRateHigh"),
                  TimelineEvent(at=t(-55.4), kind="commander_assigned", message="sre2 nhận làm Incident Commander"),
                  TimelineEvent(at=t(-50), kind="incident_resolved", message="Mọi alert đã resolved")],
        alerts=alerts, rca=rca, proposals=[proposal],
    )


# ---------------- G6-17: đề xuất xoá pod dừng vì pod đã bị thay trước khi duyệt ----------------
def incident_pod_gone() -> IncidentDetail:
    inc_id = "inc-3c4d5e6f70"
    old_pod, new_pod = "cartservice-5f7b9c8d6-q8x2m", "cartservice-5f7b9c8d6-tz4kp"
    ev = [
        Evidence(id="m-1", source="metrics", service="cartservice", observed_at=t(-118),
                 text="cartservice restarts: nền 0 → gần đây 3, đỉnh 3 lúc 00:03:00 [bất thường]",
                 ref={"tool": "metrics.resources", "signal": "restarts"}),
        Evidence(id="l-1", source="logs", service="cartservice", observed_at=t(-118.5),
                 text=f"Pod {old_pod}: ready=KHÔNG, đang CrashLoopBackOff, container kết thúc lúc 00:01:30, lý do Error",
                 ref={"tool": "k8s.pods", "pod": old_pod,
                      "snapshot": {"phase": "Running", "ready": False, "restarts": 3, "waiting_reason": "CrashLoopBackOff",
                                   "last_terminated_reason": "Error", "last_terminated_at": t(-118.5).isoformat(),
                                   "created_at": t(-60 * 24).isoformat(), "started_at": t(-118).isoformat()}}),
    ]
    rca = RCAResult(
        incident_id=inc_id, mode="live", root_cause="cartservice", fault_type="pod_failure", confidence="medium",
        top5=suspects(("cartservice", 0.81), ("frontend", 0.3)), ranking=["cartservice", "frontend"], evidence=ev,
        propagation_path=["cartservice", "frontend"],
        summary=f"Một pod cartservice crash lặp lại [l-1, m-1]; xoá pod {old_pod} để Deployment tạo pod mới.",
        cost_usd=0.004, elapsed_s=48.0, model="gpt-6-luna", started_at=t(-117), finished_at=t(-116),
    )
    reason = pod_gone_message(old_pod, "cartservice", [new_pod])
    proposal = Proposal(
        id="p_5e6f7a8b", incident_id=inc_id, action="delete_pod", target="cartservice", pod=old_pod, status="escalated",
        created_by="agent", rationale="Pod crash lặp lại, các pod khác của Deployment bình thường",
        evidence_ids=["l-1", "m-1"], diagnosed_at=t(-116),
        dry_run=DryRunResult(ok=False, output=reason, at=t(-104), phase="recheck", code="pod_gone"),
        rollback="Không cần: Deployment tự tạo pod thay thế",
        requester="sre1", approver="lead1", comment="OK, xoá pod lỗi",
        recheck=Recheck(policy="pass", dry_run="fail", reason=reason),
        error=f"Dry-run lại trước khi chạy thất bại: {reason}",
        created_at=t(-115), submitted_at=t(-114), expires_at=t(-99), decided_at=t(-104), finished_at=t(-104),
    )
    alerts = [alert("8", "PodRestarting", "cartservice", "warning", "availability", -119, inc_id)]
    return IncidentDetail(
        id=inc_id, status="failed", severity="warning", services=["cartservice"], root_cause="cartservice",
        confidence="medium", alert_ids=["al_8"], opened_at=t(-119), last_alert_at=t(-119),
        timeline=[TimelineEvent(at=t(-119), kind="incident_opened", message="Mở incident từ alertmanager: PodRestarting"),
                  TimelineEvent(at=t(-114), kind="proposal_submitted", message="sre1 gửi duyệt p_5e6f7a8b"),
                  TimelineEvent(at=t(-104), kind="execution_finished",
                                message="Không thực thi p_5e6f7a8b: dry-run lại thất bại, cần người xử lý")],
        alerts=alerts, rca=rca, proposals=[proposal],
    )


RETURN_REASON = "Phần nguyên nhân gốc còn trống, bổ sung bằng chứng từ log frontend trước khi đóng"


def incident_expired() -> IncidentDetail:
    return IncidentDetail(
        id="inc-0a1b2c3d4e", status="expired", severity="warning", services=["frontend"],
        opened_at=t(-2040), last_alert_at=t(-2039), review_status="changes_requested",  # G6-9: khớp postmortem.unused
        timeline=[TimelineEvent(at=t(-2010), kind="proposal_expired", message="Đề xuất quá hạn duyệt")],
    )


def audit_log() -> AuditLog:
    rows = [
        (t(-55), "sre2", "proposal.submit", "p_9c0d1e2f", "ok", {}),
        (t(-54.5), "sre2", "proposal.approve", "p_9c0d1e2f", "blocked", {"code": "ROLE_FORBIDDEN"}),
        (t(-54), "lead1", "proposal.approve", "p_9c0d1e2f", "ok", {"recheck": {"policy": "pass", "dry_run": "pass"}}),
        (t(-53), "system", "executor.run", "deployment/cartservice", "ok", {"action": "rollout_restart"}),
        (t(-2), "sre1", "chaos.inject", "payment-memory-leak", "ok", {"chaos_id": "ch_0f1e2d3c"}),
        (t(2.5), "sre1", "proposal.submit", "p_1a2b3c4d", "ok", {}),
    ]
    return chain(rows)


def chain(rows: list[tuple]) -> AuditLog:
    """Dựng hash chain đúng cho các dòng (at, actor, action, target, outcome, detail); trả mới nhất trước."""
    records, prev = [], GENESIS_HASH
    for i, (at, actor, action, target, outcome, detail) in enumerate(rows, start=1):
        body = {"id": i, "at": at.isoformat().replace("+00:00", "Z"), "actor": actor, "action": action,
                "target": target, "outcome": outcome, "detail": detail}
        rec = AuditRecord(**body, prev_hash=prev, hash=record_hash(prev, AuditRecord(**body, prev_hash=prev, hash=prev).model_dump(mode="json")))
        records.append(rec)
        prev = rec.hash
    return AuditLog(items=list(reversed(records)), chain_ok=True)


# ---------------- US06: audit theo incident (contract G5-04) + post-mortem (G5-03) ----------------
def incident_audit_rows() -> list[tuple]:
    """Audit của incident đã xử lý (`incident.resolved`): đúng action / target mà backend ghi thật."""
    inc, pid = "inc-9a0b1c2d3e", "p_9c0d1e2f"
    return [
        (t(-56), "agent", "proposal.create", pid, "ok",
         {"incident_id": inc, "action": "rollout_restart", "target": "cartservice", "replicas": None, "pod": None,
          "dry_run_ok": True}),
        (t(-55.5), "sre2", "incident.view", inc, "ok", {"role": "sre"}),
        (t(-55.4), "sre2", "incident.commander", inc, "ok", {"op": "claim", "to": "sre2", "role": "sre"}),
        (t(-55), "sre2", "proposal.submit", pid, "ok", {"incident_id": inc, "commander_assigned": False, "role": "sre"}),
        (t(-54.8), "lead1", "incident.view", inc, "ok", {"role": "lead"}),
        (t(-54.5), "sre2", "proposal.approve", pid, "blocked",
         {"code": "ROLE_FORBIDDEN", "message": "Cần vai trò lead", "role": "sre"}),
        (t(-54), "lead1", "proposal.approve", pid, "ok",
         {"incident_id": inc, "recheck": {"policy": "pass", "dry_run": "pass"}, "role": "lead"}),
        (t(-53), "system", "executor.run", pid, "ok", {"incident_id": inc, "action": "rollout_restart",
                                                       "target": "cartservice", "status": "executed"}),
    ]


def incident_audit() -> AuditLog:
    """`GET /audit?incident_id=inc-9a0b1c2d3e` (mock: chuỗi riêng; log thật thì id lấy từ log chung, không liên tục)."""
    return chain(incident_audit_rows())


def postmortems() -> tuple[PostMortem, PostMortem]:
    inc = incident_resolved()
    sections = build_sections(inc, incident_audit().items)
    draft = PostMortem(incident_id=inc.id, status="draft", revision=0, sections=sections,
                       markdown=render_markdown(inc.id, sections), generated_at=t(-49), memory=suggest_memory(inc),
                       review_status=derive_review_status(inc.status, 0, required=postmortem_requirement(inc) is not None),
                       required_reason=postmortem_requirement(inc))
    edited = PostMortemSections(**{
        **sections.model_dump(),
        "outcome": sections.outcome + "\n\n**Ghi chú của SRE:** cartservice chạy lại bình thường sau restart; "
                                      "theo dõi thêm 1 giờ không thấy lỗi lặp lại.",
    })
    saved = PostMortem(incident_id=inc.id, status="saved", revision=1, sections=edited,
                       markdown=render_markdown(inc.id, edited), generated_at=t(-49), saved_by="sre2", saved_at=t(-40),
                       memory=PostMortemMemory(use=True, service="cartservice", fault_type="pod_failure",
                                               remediation="effective"),
                       review_status="in_review")
    return draft, saved


def postmortem_closed(saved: PostMortem) -> PostMortem:
    """G6-9: Team Lead trả lại revision 1, SRE lưu revision 2, Team Lead đóng → post-mortem khóa."""
    reviews = [
        PostMortemReview(seq=1, action="return", revision=1, actor="lead1", at=t(-35),
                         reason="Ghi rõ vì sao chọn restart thay vì scale, kèm số liệu sau khi restart"),
        PostMortemReview(seq=2, action="close", revision=2, actor="lead1", at=t(-20)),
    ]
    return saved.model_copy(update={"revision": 2, "saved_at": t(-30), "review_status": "closed", "reviews": reviews})


def postmortem_unused() -> PostMortem:
    inc = incident_expired()
    sections = PostMortemSections(timeline="- Đề xuất quá hạn duyệt", root_cause="Chưa xác định nguyên nhân gốc.",
                                  remediation="_Không có._", outcome="Đề xuất chưa được thực thi.")
    return PostMortem(incident_id=inc.id, status="saved", revision=2, sections=sections,
                      markdown=render_markdown(inc.id, sections), generated_at=t(-2010), saved_by="sre1",
                      saved_at=t(-2000), memory=PostMortemMemory(use=False), review_status="changes_requested",
                      reviews=[PostMortemReview(seq=1, action="return", revision=2, actor="lead1", at=t(-1990),
                                                reason=RETURN_REASON)])


def knowledge_postmortems(saved: PostMortem, unused: PostMortem) -> PostMortemMemoryPage:
    from src.services.knowledge_catalog import _pm_item

    rows = [
        (saved.incident_id, saved.revision, saved.sections.model_dump(), saved.memory.model_dump(), saved.saved_by,
         saved.saved_at, "resolved", 1, t(-5), "inc-7f3a9c21d0"),
        (unused.incident_id, unused.revision, unused.sections.model_dump(), unused.memory.model_dump(), unused.saved_by,
         unused.saved_at, "expired", 0, None, None),
    ]
    items = [_pm_item(r) for r in rows]
    return PostMortemMemoryPage(items=items, total=len(items), limit=50, offset=0)


def chaos_status() -> ChaosStatus:
    sc = CHAOS_SCENARIOS[0]
    run = ChaosRun(id="ch_0f1e2d3c", scenario=sc.id, target=sc.target, fault_type=sc.fault_type, started_by="sre1",
                   started_at=t(-2), expires_at=t(8))
    return ChaosStatus(active=run, cooldown_until=t(3))


# ---------------- trang Memory (G4-14) ----------------
def knowledge_summary() -> KnowledgeSummary:
    return KnowledgeSummary(
        sources=[SourceStats(source="runbook", count=35, with_vector=35, last_updated_at=t(-600)),
                 SourceStats(source="train_incident", count=215, with_vector=215, last_updated_at=t(-600)),
                 SourceStats(source="rejection", count=3, with_vector=0, last_updated_at=t(-30))],
        # Đúng phân bố của knowledge/train_incidents/cards.jsonl: RE1-OB 5 loại × 25, RE2-SS 6 loại × 15 = 215
        train_breakdown=[TrainBucket(dataset=d, fault=f, count=n, with_vector=n)
                         for d, faults, n in (("re1-ob", ("cpu", "delay", "disk", "loss", "mem"), 25),
                                              ("re2-ss", ("cpu", "delay", "disk", "loss", "mem", "socket"), 15))
                         for f in faults],
        runbook_documents=7, rejections_active=2, rejections_retracted=1,
        embedding_models=["text-embedding-3-small"], last_ingest_at=t(-600),
        postmortems_saved=2, postmortems_in_memory=1,
    )


def _rejection(pid: str, inc: str, action: str, target: str, reason: str, at: float, *, replicas=None, root=None,
               fault=None, retraction=None, cited=0, last_cited=None) -> RejectionMemoryItem:
    act = action + (f" về {replicas} replica" if replicas else "")
    verdict = f"kết luận root cause {root} ({fault})" if root else "chưa có kết luận root cause"
    return RejectionMemoryItem(
        id=f"rej-{pid}", title=f"Từ chối {action} {target} ({inc})",
        content=f"Đề xuất {act} Deployment {target} cho incident {inc} ({verdict}) bị Team Lead lead1 từ chối lúc "
                f"{t(at):%Y-%m-%d %H:%M} UTC.\nLý do từ chối: {reason}",
        reason=reason, action=action, target=target, replicas=replicas, service=root or target, root_cause=root,
        fault_type=fault, incident_id=inc, proposal_id=pid, rejected_by="lead1", requester="sre1",
        rejected_at=t(at), status="retracted" if retraction else "active", retraction=retraction,
        cited_count=cited, last_cited_at=t(last_cited) if last_cited is not None else None,
        last_cited_incident_id="inc-7f3a9c21d0" if cited else None,
    )


def knowledge_rejections() -> RejectionPage:
    items = [
        _rejection("p_5e6f7a8b", "inc-4d5e6f7a8b", "rollout_restart", "paymentservice",
                   "Restart không giúp: OOM do memory limit quá thấp, cần tăng limit (ngoài allowlist)", -30,
                   root="paymentservice", fault="mem", cited=2, last_cited=0.5),
        _rejection("p_1a2b3c4d", "inc-1a2b3c4d5e", "scale", "frontend", "Đang có đợt tải giả lập, không scale", -1440,
                   replicas=3, root="frontend", fault="cpu"),
        _rejection("p_0a1b2c3d", "inc-0a1b2c3d4e", "rollout_restart", "cartservice",
                   "Không restart cartservice giờ cao điểm", -2880, root="cartservice", fault="pod_failure", cited=1,
                   last_cited=-60,
                   retraction=Retraction(retracted_by="lead1", retracted_at=t(-20),
                                         reason="Quy định giờ cao điểm đã bỏ, restart lại được")),
    ]
    return RejectionPage(items=items, total=len(items), limit=50, offset=0)


def knowledge_runbooks():
    """Runbook thật trong knowledge/runbooks (qua đúng parser của ingest), để G4-13 / G4-15 hiển thị nội dung thật."""
    import importlib.util

    from src.services.knowledge_catalog import _runbook_detail, _runbook_summary

    spec = importlib.util.spec_from_file_location("ingest_knowledge", ROOT / "scripts" / "ingest_knowledge.py")
    ik = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = ik  # dataclass cần module trong sys.modules
    spec.loader.exec_module(ik)
    docs: dict[str, list[tuple]] = {}
    for c in ik.load_runbooks():
        docs.setdefault(c.metadata["runbook_id"], []).append((c.id, c.source, c.title, c.content, c.metadata, True,
                                                              t(-600)))
    summaries = [_runbook_summary(doc_id, rows) for doc_id, rows in sorted(docs.items())]
    return summaries, _runbook_detail("rb-02-memory-oom", docs["rb-02-memory-oom"])


# ---------------- bối cảnh incident (G5-22): dựng bằng đúng hàm của src/services/incident_context.py ----------------
def incident_context_pending() -> IncidentContext:
    import math

    from src.datasources.base import MetricSeries, Sample
    from src.services.incident_context import impact_series

    inc = incident_pending()
    alert_time = min(a.starts_at for a in inc.alerts)
    start, end = alert_time - timedelta(minutes=30), t(12)

    def series(signal, before, after, ramp_min=2.0):
        pts, ts, i = [], start, 0
        while ts <= end:
            k = min(1.0, max(0.0, (ts - alert_time).total_seconds() / 60 / ramp_min))
            wobble = 1 + 0.04 * math.sin(i * 1.3)  # dao động nhẹ, xác định (file sinh ra ổn định)
            pts.append(Sample(ts, round((before + (after - before) * k) * wobble, 6)))
            ts, i = ts + timedelta(seconds=30), i + 1
        return MetricSeries("frontend", signal, pts, query=f'aiops:service_{signal}:1m{{service="frontend"}}')

    impact = impact_series([series("error_ratio", 0.004, 0.061), series("latency_p99_seconds", 0.24, 1.8),
                            series("request_rate", 44, 41)], alert_time)
    changes = [
        Change(at=t(1.6), kind="oom_killed", service="paymentservice", object="Pod/paymentservice-6d9f7b8c4-x2k9p",
               message="Container server kết thúc (OOMKilled, exit 137); tổng 2 lần restart từ khi pod chạy"),
        Change(at=t(1.2), kind="k8s_warning", service="paymentservice", object="Pod/paymentservice-6d9f7b8c4-x2k9p",
               message="BackOff: Back-off restarting failed container server", count=3),
        Change(at=t(0.8), kind="k8s_warning", service="frontend", object="Pod/frontend-7c9d8b6f5-q8w2e",
               message="Unhealthy: Readiness probe failed: context deadline exceeded", count=4),
    ]
    coverage = [SourceCoverage(source=src, ok=True) for src in
                ("prometheus", "k8s_pods", "k8s_events", "k8s_replicasets", "proposals")]
    return IncidentContext(
        incident_id=inc.id, generated_at=end, alert_time=alert_time, window_start=start, window_end=end,
        impact_services=["frontend"], impact=impact, changes=changes, coverage=coverage, untraced=["cartservice"],
    )


# ---------------- incident thật (G6-17): inc-016e3985a6, pod_failure recommendationservice trên testing 06/12 ----------
# Dữ liệu đọc từ Postgres + Prometheus của testing (tests/fixtures/incidents/inc-016e3985a6/), đi qua đúng model và hàm
# của backend, để review UI evidence trên đúng số liệu người dùng đã thấy. Bối cảnh (/context) không lưu DB: dựng lại
# từ chuỗi Prometheus đã chụp + sổ thay đổi + đề xuất; không có nguồn đọc pod/event trực tiếp (đã mất sau restart).
REAL_DIR = ROOT / "tests" / "fixtures" / "incidents" / "inc-016e3985a6"


def _real(name: str):
    return json.loads((REAL_DIR / f"{name}.json").read_text(encoding="utf-8"))


def _real_verification(rca: RCAResult) -> Verification:
    """G6-17 (chủ đề B): RCA thật lưu trước khi có `rca.verification`. Dựng lại từ output thật của bước `grounding`
    (grounded / dropped / bad_edges) + evidence đã lưu (nguồn được tính, như `check_grounding`). Verifier lúc đó chưa
    kiểm ID của ruled_out nên để trống phần ruled_out thay vì đoán."""
    out = next(s["output"] for s in _real("steps") if s["name"] == "grounding")
    involved = set(rca.propagation_path) | {rca.root_cause}
    sources = {s for e in rca.evidence if e.id in out["grounded_ids"] and (e.service is None or e.service in involved)
               and (s := signal_source(e.source, e.ref))}
    return Verification(
        grounded_ids=out["grounded_ids"], sources_counted=sorted(sources), path_checked=True,
        path_valid=not out["bad_edges"], dropped_refs=out["dropped_refs"],
        dropped=[DroppedEvidence(id=i, reason="missing", scope="conclusion") for i in out["dropped_ids"]],
    )


def incident_real() -> IncidentDetail:
    rca = RCAResult(**_real("rca"))
    rca.verification = _real_verification(rca)
    return IncidentDetail(
        **_real("incident"),
        alerts=[Alert(**a) for a in _real("alerts")],
        rca=rca,
        proposals=[Proposal(**p) for p in _real("proposals")],
    )


def incident_context_real() -> IncidentContext:
    from src.datasources.base import MetricSeries, Sample
    from src.models.changes import ChangeEvent
    from src.services.incident_context import impact_series, merge_changes, proposal_changes, window_of

    inc = incident_real()
    now = datetime(2026, 12, 7, 7, 0, tzinfo=UTC)  # mở trang sau khi đã xử lý: cửa sổ dừng 5' sau resolved_at
    alert_time, w = window_of(inc, now)
    series = []
    for signal, s in _real("prometheus_frontend").items():
        pts = [Sample(datetime.fromtimestamp(ts, UTC), float(v)) for ts, v in s["values"]]
        series.append(MetricSeries("frontend", signal, [p for p in pts if w.start <= p.ts <= w.end], query=s["query"]))
    changes = merge_changes(
        {"change_log": [ChangeEvent(**e) for e in _real("change_events")], "proposals": proposal_changes(inc.proposals)},
        {p.id for p in inc.proposals},
    )
    coverage = [SourceCoverage(source=src, ok=True) for src in
                ("prometheus", "k8s_pods", "k8s_events", "k8s_replicasets", "change_log", "proposals")]
    return IncidentContext(
        incident_id=inc.id, generated_at=now, alert_time=alert_time, window_start=w.start, window_end=w.end,
        impact_services=["frontend"], impact=impact_series(series, alert_time),
        changes=sorted(changes, key=lambda c: c.at, reverse=True), coverage=coverage, untraced=["recommendationservice"],
    )


def agent_trace_real() -> AgentTrace:
    from dataclasses import fields

    from src.services.agent_trace import StepRecord, get_trace

    keep = {f.name for f in fields(StepRecord)}
    rows = [StepRecord(**{k: v for k, v in r.items() if k in keep}) for r in _real("steps")]
    for r in rows:
        for k in ("started_at", "ended_at"):
            if isinstance(getattr(r, k), str):
                setattr(r, k, datetime.fromisoformat(getattr(r, k)))

    class _Ledger:
        storage = "postgres"

        def add(self, rec):
            raise NotImplementedError

        def steps(self, incident_id):
            return [r for r in rows if r.incident_id == incident_id]

    inc = incident_real()
    return get_trace(inc.id, trace_url=inc.rca.trace_url if inc.rca else None, ledger=_Ledger())


# PRD v2.39: incident tự hết như ngoài thực tế (đa số là alert nặng tự hết sau vài phút, không HITL) để màn danh sách
# thấy luật "không phải incident nào cũng cần post-mortem". Chỉ vào danh sách (không có file chi tiết).
AUTO_RESOLVED = [
    # id, alertname, service, severity, phút mở so với T0, kéo dài (phút), IC
    ("inc-a1c0de0001", "PodRestarting", "paymentservice", "critical", -400, 3, None),
    ("inc-a1c0de0002", "ServiceLatencyP99High", "checkoutservice", "critical", -380, 4, None),
    ("inc-a1c0de0003", "ContainerCPUThrottled", "paymentservice", "warning", -360, 6, None),
    ("inc-a1c0de0004", "ServiceTrafficDrop", "checkoutservice", "warning", -340, 2, None),
    ("inc-a1c0de0005", "ServiceErrorRateHigh", "paymentservice", "error", -320, 2, "sre1"),
    ("inc-a1c0de0006", "ContainerMemoryNearLimit", "cartservice", "critical", -300, 25, "sre1"),  # SEV0 kéo dài: cần
    ("inc-a1c0de0007", "ServiceErrorRateHigh", "frontend", "error", -280, 3, None),
    ("inc-a1c0de0008", "ContainerCPUThrottled", "adservice", "warning", -260, 1, None),
]


def incidents_auto_resolved() -> list[IncidentDetail]:
    out = []
    for inc_id, name, service, severity, at, minutes, ic in AUTO_RESOLVED:
        a = alert(inc_id[-4:], name, service, severity, "errors", at, inc_id, status="resolved")
        a = a.model_copy(update={"ends_at": t(at + minutes)})
        out.append(IncidentDetail(
            id=inc_id, status="resolved", severity=severity, services=[service], alert_ids=[a.id], opened_at=t(at),
            last_alert_at=t(at), resolved_at=t(at + minutes), commander=ic, commander_since=t(at + 0.5) if ic else None,
            timeline=[
                TimelineEvent(at=t(at), kind="incident_opened", message=f"Mở incident từ alertmanager: {name}"),
                TimelineEvent(at=t(at), kind="alert_firing", message=f"[alertmanager] {name} {service}", alert_id=a.id),
                TimelineEvent(at=t(at + minutes), kind="alert_resolved", message=name, alert_id=a.id),
                TimelineEvent(at=t(at + minutes), kind="incident_resolved", message="Mọi alert đã resolved"),
            ],
            alerts=[a],
        ))
    return out


def summary(d: IncidentDetail) -> IncidentListItem:
    return IncidentListItem(**d.model_dump(include=set(IncidentListItem.model_fields)))


def build() -> dict[str, object]:
    """Tên file → dữ liệu JSON."""
    details = {
        "incident.awaiting_approval": incident_pending(),
        "incident.draft_proposal": incident_draft(),
        "incident.uncertain": incident_uncertain(),
        "incident.no_action": incident_no_action(),  # G5-20: vào danh sách để UI thấy badge "Cần người xử lý"
        "incident.resolved": incident_resolved(),
        "incident.expired": incident_expired(),
        "incident.real_pod_failure": incident_real(),  # G6-17: inc-016e3985a6 (dữ liệu thật của testing)
        "incident.pod_gone": incident_pod_gone(),  # G6-17: xoá pod dừng vì pod đã bị thay trước khi duyệt
    }
    listed = list(details.values()) + incidents_auto_resolved()  # v2.39: thêm incident tự hết (chỉ trong danh sách)
    for d in listed:  # G6-9: incident chưa có post-mortem → not_ended / pending / not_required (tính như backend)
        if d.review_status is None:
            d.review_status = derive_review_status(d.status, 0, required=postmortem_requirement(d) is not None)
    dump = lambda m: m.model_dump(mode="json")  # noqa: E731
    out: dict[str, object] = {name: dump(d) for name, d in details.items()}
    # G6-13 / G6-12: contract fixtures for the authenticated chat history endpoints.
    chat_session = ChatSessionSummary(id="a" * 32, title="Vì sao checkoutservice chậm?", incident_id="inc-7f3a9c21d0",
                                      created_at=t(20), updated_at=t(21), turns=1)
    chat_turn = ChatTurn(seq=1, question=chat_session.title, answer="Agent đang kiểm tra checkoutservice.", tool_calls=[],
                         partial=False, cost_usd=0.001, at=t(21))
    out["chat.sessions"] = [dump(chat_session)]
    out["chat.session.detail"] = dump(ChatSessionDetail(session=chat_session, turns=[chat_turn]))
    out["incidents"] = [dump(summary(d)) for d in sorted(listed, key=lambda d: d.opened_at, reverse=True)]
    out["context.awaiting_approval"] = dump(incident_context_pending())
    out["trace.awaiting_approval"] = dump(agent_trace_pending())  # G5-30: GET /incidents/{id}/trace
    out["context.real_pod_failure"] = dump(incident_context_real())  # G6-17
    out["trace.real_pod_failure"] = dump(agent_trace_real())  # G6-17
    out["trace.empty"] = dump(AgentTrace(incident_id="inc-7f3a9c21d0", status="empty", storage="postgres"))
    out["me.sre1"] = dump(User(username="sre1", role="sre", display_name="SRE 1"))
    out["me.sre2"] = dump(User(username="sre2", role="sre", display_name="SRE 2"))
    out["me.lead1"] = dump(User(username="lead1", role="lead", display_name="Team Lead"))
    # G5-23 / G5-24: GET /auth/demo-login lúc bật (tới hết ngày giả định) và lúc tắt.
    out["auth.demo_login.enabled"] = dump(DemoLoginInfo(
        enabled=True, until=datetime(2026, 12, 18, 16, 59, tzinfo=UTC),
        accounts=[User(username="sre1", role="sre", display_name="SRE 1"),
                  User(username="sre2", role="sre", display_name="SRE 2"),
                  User(username="lead1", role="lead", display_name="Team Lead")]))
    out["auth.demo_login.disabled"] = dump(DemoLoginInfo(enabled=False))
    # G5-25: GET /auth/turnstile. Lúc bật dùng site key thử của Cloudflare (luôn qua, hiện widget), không phải key thật.
    out["auth.turnstile.enabled"] = dump(TurnstileInfo(enabled=True, site_key="1x00000000000000000000AA"))
    out["auth.turnstile.disabled"] = dump(TurnstileInfo(enabled=False))
    out["chaos.scenarios"] = [dump(s) for s in CHAOS_SCENARIOS]
    out["chaos.status"] = dump(chaos_status())
    out["audit"] = dump(audit_log())
    out["audit.incident.resolved"] = dump(incident_audit())
    draft, saved = postmortems()
    unused = postmortem_unused()
    out["postmortem.draft"] = dump(draft)
    out["postmortem.saved"] = dump(saved)
    out["postmortem.unused"] = dump(unused)
    out["postmortem.closed"] = dump(postmortem_closed(saved))  # G6-9
    out["finops.summary"] = dump(finops_summary())
    # G5-45: GET /eval/summary = chính eval/results/dashboard.json (export_dashboard.py), qua validate của model.
    out["eval.summary"] = dump(EvalSummary.model_validate_json(
        (ROOT / "eval/results/dashboard.json").read_text(encoding="utf-8")))
    out["knowledge.summary"] = dump(knowledge_summary())
    out["knowledge.rejections"] = dump(knowledge_rejections())
    out["knowledge.postmortems"] = dump(knowledge_postmortems(saved, unused))
    runbooks, runbook = knowledge_runbooks()
    out["knowledge.runbooks"] = [dump(r) for r in runbooks]
    out["knowledge.runbook.rb-02-memory-oom"] = dump(runbook)
    out["errors"] = {
        code: {"error": {"code": code, "message": msg}}
        for code, msg in [
            ("UNAUTHENTICATED", "Chưa đăng nhập"),
            ("INVALID_CREDENTIALS", "Sai tên đăng nhập hoặc mật khẩu"),
            ("CAPTCHA_FAILED", "Xác minh chống bot không thành công, thử lại"),
            ("ROLE_FORBIDDEN", "Chỉ Team Lead được duyệt đề xuất"),
            ("SELF_APPROVAL_FORBIDDEN", "Người duyệt phải là Team Lead và khác người gửi"),
            ("ACTION_NOT_ALLOWED", "Hành động ngoài allowlist hoặc ngoài namespace boutique"),
            ("INVALID_STATE", "Đề xuất không ở trạng thái pending"),
            ("PROPOSAL_EXPIRED", "Đề xuất đã quá 15 phút, cần gửi lại"),
            ("CHAOS_ALREADY_RUNNING", "Đang có sự cố khác chạy"),
            ("CHAOS_COOLDOWN", "Mỗi tài khoản chỉ tạo 1 sự cố mỗi 5 phút"),
            ("VALIDATION_ERROR", "body.reason: String should have at least 3 characters"),
            ("NOT_IMPLEMENTED", "Chưa hiện thực, xem ticket MVP-06"),
            ("ALREADY_RETRACTED", "Lý do reject này đã được thu hồi"),
            ("KNOWLEDGE_LEAK", "Lý do thu hồi nhắc case đề đánh giá hoặc inject_time, không được lưu"),
            ("KNOWLEDGE_UNAVAILABLE", "Chưa cấu hình cơ sở dữ liệu nên chưa có kho tri thức"),
            ("INCIDENT_NOT_ENDED", "Incident đang ở trạng thái awaiting_approval, chỉ có post-mortem khi đã kết thúc"),
            ("POSTMORTEM_CONFLICT", "Post-mortem đã được lưu ở revision 2 (đang sửa từ 1); tải lại rồi sửa tiếp"),
            # G6-9: review post-mortem sau sự cố
            ("POSTMORTEM_CLOSED", "Post-mortem đã được Team Lead đóng review; muốn sửa thì Team Lead mở lại"),
            ("INCIDENT_NOT_RESOLVED", "Incident đang ở trạng thái expired, chỉ đóng review khi đã resolved"),
            ("POSTMORTEM_NOT_SAVED", "Chưa có post-mortem nào được SRE lưu, chưa đóng review được"),
            ("REVIEW_CONFLICT", "Post-mortem đã có revision 3 (đang xem 2); tải lại rồi review"),
            ("INVALID_REVIEW_TRANSITION", "Không đóng được khi review đang ở changes_requested (đã trả lại, chờ SRE sửa)"),
        ]
    }
    return out


def agent_trace_pending() -> AgentTrace:
    """G5-30: quá trình chẩn đoán của incident 1 (payment memory leak), cùng hình dạng output thật của các span:
    evidence layer → RAG → 2 vòng ReAct (vòng 1 gọi 2 tool, vòng 2 kết luận nhưng checklist còn thiếu, vòng 3 đạt)
    → Verifier → tạo đề xuất. Mỗi lời gọi LLM 1 200 token, $0.0133."""
    inc_id = "inc-7f3a9c21d0"
    steps: list[AgentStep] = []

    def step(name, kind, start, end, parent=None, *, status="ok", input=None, output=None, metadata=None,
             model=None, tokens=0, cost=0.0, message=None) -> int:
        seq = len(steps) + 1
        steps.append(AgentStep(
            seq=seq, parent_seq=parent, name=name, kind=kind, stage=stage_of(name), status=status,
            status_message=message, started_at=t(start), ended_at=t(end),
            duration_ms=round((end - start) * 60_000), input=input, metadata=metadata, output=output,
            model=model, tokens=tokens, cost_usd=cost))
        return seq

    luna = "gpt-6-luna"
    root = step("incident", "chain", 1.0, 1.8, input={"incident_id": inc_id, "generation": 1,
                "alerts": ["MemoryNearLimit", "ServiceErrorRateHigh", "ServiceLatencyHigh"]},
                metadata={"generation": 1, "alerts": 3})
    diag = step("diagnose", "agent", 1.0, 1.75, root, input={"incident_id": inc_id, "alerts": 3},
                metadata={"model": luna, "runs": 1})
    step("topology", "span", 1.0, 1.02, diag, input={"window": [t(-11).isoformat(), t(1).isoformat()]},
         output={"nodes": 12, "edges": 15, "static_edges": 4})
    step("ranking", "span", 1.02, 1.06, diag, input={"k": 5, "alerts": 3}, output=[
        {"rank": s.rank, "service": s.service, "score": s.score, "per_method": s.per_method}
        for s in suspects(("paymentservice", 0.91), ("checkoutservice", 0.42), ("frontend", 0.31),
                          ("currencyservice", 0.08), ("cartservice", 0.05))])
    inv = step("investigate", "chain", 1.06, 1.68, diag, metadata={"run_index": 0, "timeout_s": 150.0},
               output={"root_cause": "paymentservice", "ranking": ["paymentservice", "checkoutservice", "frontend"],
                       "cost_usd": 0.04, "tokens": 3600, "iterations": 3, "tool_calls": 2})
    step("collect", "tool", 1.06, 1.1, inv, input={"suspects": ["paymentservice", "checkoutservice", "frontend",
                                                                 "currencyservice", "cartservice"]},
         output={"counts": {"metrics": 9, "logs": 3, "traces": 4, "topology": 5}, "evidence": 26,
                 "notes": ["cartservice không phát span (không có tracing): chỉ thấy qua span client của caller."]})
    rag = step("rag", "chain", 1.1, 1.12, inv, metadata={"use_rag": True},
               output={"documents": ["rb-02-memory-oom#phan-biet", "re1-ob-0002"], "errors": [], "cost_usd": 0.000002})
    step("search_knowledge", "retriever", 1.1, 1.11, rag, input={"services": ["paymentservice", "checkoutservice"]},
         output={"hits": 2, "cost_usd": 0.000002})
    it1 = step("iteration-1", "chain", 1.12, 1.3, inv, metadata={"round": 0, "forced": None},
               output={"tool_calls": ["get_pod_status", "get_error_logs"], "final": False, "cost_usd": 0.0133})
    step("llm", "generation", 1.12, 1.25, it1, input={"messages": 2}, metadata={"call": 1}, model=luna,
         tokens=1200, cost=0.0133, output=(
             '{"thought": "Memory payment tăng đều tới gần limit, cần xem pod có OOMKilled không và log lỗi phía '
             'checkout.", "tool_calls": [{"name": "get_pod_status", "args": {"service": "paymentservice"}}, '
             '{"name": "get_error_logs", "args": {"service": "checkoutservice"}}]}'))
    step("tool:get_pod_status", "tool", 1.25, 1.27, inv, input={"service": "paymentservice"}, metadata={"round": 1},
         output={"tool": "get_pod_status", "args": {"service": "paymentservice"}, "ok": True, "error": None,
                 "evidence_ids": ["l-1"], "references": [],
                 # G6-17: phần đầu nội dung tool mà LLM đọc (cắt có báo)
                 "content": "[l-1] Pod paymentservice-6d9f7b8c4-x2k9p: restart 2 lần, lần cuối lý do OOMKilled "
                            "(exit 137) lúc 02:00:41Z; Ready=False 38 s… (cắt, còn 412 ký tự)"})
    step("tool:get_error_logs", "tool", 1.27, 1.3, inv, input={"service": "checkoutservice"}, metadata={"round": 1},
         output={"tool": "get_error_logs", "args": {"service": "checkoutservice"}, "ok": True, "error": None,
                 "evidence_ids": ["t-1"], "references": []})
    it2 = step("iteration-2", "chain", 1.3, 1.45, inv, metadata={"round": 1, "forced": None},
               output={"tool_calls": [], "final": True, "cost_usd": 0.0266})
    step("llm", "generation", 1.3, 1.45, it2, input={"messages": 5}, metadata={"call": 2}, model=luna, tokens=1200,
         cost=0.0133, output='{"root_cause": "paymentservice", "fault_type": "mem", "evidence_ids": ["m-1", "l-1"], …}')
    step("checklist", "guardrail", 1.45, 1.45, inv, status="warning", input={"round": 1}, output={
        "missing": ["nghi phạm top-5 chưa được xét (đưa vào ruled_out kèm lý do, hoặc trích evidence): "
                    "currencyservice, cartservice"],
        "items": {"root_cause": "paymentservice", "sources": ["logs", "metrics"], "sources_ok": True,
                  "dropped_ids": [], "path_valid": True, "bad_edges": [],
                  "suspects": ["paymentservice", "checkoutservice", "frontend", "currencyservice", "cartservice"],
                  "unconsidered": ["currencyservice", "cartservice"]},
        "accepted": False, "forced": None})
    it3 = step("iteration-3", "chain", 1.45, 1.67, inv, metadata={"round": 1, "forced": None},
               output={"tool_calls": [], "final": True, "cost_usd": 0.04})
    step("llm", "generation", 1.45, 1.67, it3, input={"messages": 7}, metadata={"call": 3}, model=luna, tokens=1200,
         cost=0.0134, output='{"root_cause": "paymentservice", "fault_type": "mem", "ruled_out": [...], …}')
    step("checklist", "guardrail", 1.67, 1.67, inv, input={"round": 1}, output={
        "missing": [],
        "items": {"root_cause": "paymentservice", "sources": ["logs", "metrics", "traces"], "sources_ok": True,
                  "dropped_ids": [], "path_valid": True, "bad_edges": [],
                  "suspects": ["paymentservice", "checkoutservice", "frontend", "currencyservice", "cartservice"],
                  "unconsidered": []},
        "accepted": True, "forced": None})
    step("grounding", "guardrail", 1.68, 1.69, diag, output={
        "confidence": "high", "uncertain_reason": None, "grounded": 3, "grounded_ids": ["m-1", "l-1", "t-1"],
        "dropped_ids": [], "dropped_reasons": {}, "ruled_out_grounded": 1, "ruled_out_dropped_ids": [],
        "bad_edges": [], "sources": ["logs", "metrics", "traces"], "path_checked": True, "path_valid": True,
        "rule_reason": None, "citations": ["rb-02-memory-oom#phan-biet", "re1-ob-0002"],
        "dropped_refs": [], "cost_usd": 0.04, "budget_usd": 1.0})
    step("propose", "tool", 1.75, 1.8, root,
         input={"action": "rollout_restart", "target": "paymentservice", "replicas": None,
                "rationale": "Restart giải phóng bộ nhớ trong lúc tìm nguyên nhân rò rỉ"},
         output={"outcome": "created", "proposal": "p_1a2b3c4d", "status": "draft",
                 "dry_run": {"ok": True, "output": "deployment.apps/paymentservice restarted (server dry run)"}})
    steps[0] = steps[0].model_copy(update={"output": {"outcome": "awaiting_approval", "proposal": "p_1a2b3c4d",
                                                      "cost_usd": 0.04}})
    llm = [s for s in steps if s.kind == "generation"]
    return AgentTrace(
        incident_id=inc_id, generation=1, generations=[1], status="done", started_at=t(1.0), finished_at=t(1.8),
        duration_ms=48_000, cost_usd=round(sum(s.cost_usd for s in llm), 6), tokens=sum(s.tokens for s in llm),
        embedding_cost_usd=0.000002, budget_usd=1.0,  # G6-17
        llm_calls=len(llm), tool_calls=sum(1 for s in steps if s.name.startswith("tool:")),
        trace_url="https://cloud.langfuse.com/project/demo/traces/7f3a9c21d0", storage="postgres", steps=steps)


def finops_summary() -> FinOpsSummary:
    """7 ngày (G5-02): chẩn đoán 3 incident (1 chạy lại), embedding tìm runbook, 4 câu chat của 2 người, 1 lượt timeout."""
    from src.config import Settings

    now = t(60 * 24 * 6 + 90)  # 26/11 03:30 UTC = 10:30 giờ VN, ngày thứ 7 tính từ 20/11
    luna, emb = "gpt-6-luna", "text-embedding-3-small"

    def ev(minutes: float, cost: float, component: str, *, kind="llm", model=luna, ok=True, tin=0, tout=0, ms=None,
           **ctx) -> UsageEvent:
        return UsageEvent(kind=kind, model=model, ok=ok, component=component, at=t(minutes), cost_usd=cost,
                          input_tokens=tin, output_tokens=tout, latency_ms=ms, error=None if ok else "TimeoutError",
                          **ctx)

    events = []
    for day, inc, rounds in ((0, "inc-7f3a9c21d0", 5), (2, "inc-9a0b1c2d3e", 4), (5, "inc-2b4c6d8e0f", 6)):
        base = day * 60 * 24
        for r in range(rounds):
            events.append(ev(base + r, 0.0006, "rca", tin=4200, tout=380, ms=6000 + 500 * r, incident_id=inc,
                             request_id=f"{inc}:1"))
        events.append(ev(base + 0.5, 0.000001, "rca", kind="embedding", model=emb, tin=60, ms=180, incident_id=inc,
                         request_id=f"{inc}:1"))
    events += [ev(60 * 24 * 2 + 30 + r, 0.0007, "rca", tin=4600, tout=420, ms=7000, incident_id="inc-9a0b1c2d3e",
                  request_id="inc-9a0b1c2d3e:2") for r in range(3)]  # SRE chạy lại chẩn đoán
    events.append(ev(60 * 24 * 5 + 7, 0.0, "rca", ok=False, ms=120000, incident_id="inc-2b4c6d8e0f",
                     request_id="inc-2b4c6d8e0f:1"))
    for i, (user, q, calls) in enumerate((("sre1", "q1", 3), ("sre1", "q2", 2), ("lead1", "q3", 4), ("sre2", "q4", 1))):
        for c in range(calls):
            events.append(ev(60 * 24 * 6 + 10 * i + c, 0.0009, "chat", tin=5200, tout=260, ms=3500 + 400 * c,
                             session_id=f"s-{user}", request_id=q, username=user))
    events.append(ev(-60, 0.0007, "ingest", kind="embedding", model=emb, tin=33587, ms=2400))  # init container
    return summarize(events, now=now, days=7, settings=Settings(_env_file=None, llm_daily_budget_usd=2.0,
                                                                finops_utc_offset_hours=7), storage="postgres")


def render(data: object) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def main(argv: list[str]) -> int:
    files = {MOCK_DIR / f"{name}.json": render(data) for name, data in build().items()}
    if "--check" in argv:
        stale = [p.name for p, text in files.items() if not p.exists() or p.read_text(encoding="utf-8") != text]
        if stale:
            print("Mock lệch schema, chạy: python scripts/gen_api_mocks.py →", ", ".join(stale))
            return 1
        return 0
    MOCK_DIR.mkdir(parents=True, exist_ok=True)
    for p, text in files.items():
        p.write_text(text, encoding="utf-8")
    print(f"Đã ghi {len(files)} file vào {MOCK_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
