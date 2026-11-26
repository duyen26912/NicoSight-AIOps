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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.models.audit import GENESIS_HASH, AuditLog, AuditRecord, record_hash  # noqa: E402
from src.models.auth import User  # noqa: E402
from src.models.chaos import CHAOS_SCENARIOS, ChaosRun, ChaosStatus  # noqa: E402
from src.models.incident import Alert, Incident, IncidentDetail, TimelineEvent  # noqa: E402
from src.models.proposal import BlastRadius, DryRunResult, Proposal, Recheck  # noqa: E402
from src.models.rca import Citation, Evidence, RCAResult, Recommendation, RuledOut, RunResult, Suspect  # noqa: E402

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
                 ref={"tool": "k8s.pod_status", "pod": "paymentservice-6d9f7b8c4-x2k9p"}),
        Evidence(id="t-1", source="traces", service="checkoutservice", observed_at=t(1.5),
                 text="12/40 span checkoutservice → paymentservice/Charge lỗi UNAVAILABLE",
                 ref={"tool": "jaeger.search", "service": "checkoutservice", "operation": "PaymentService/Charge"}),
    ]
    run = RunResult(
        ranking=["paymentservice", "checkoutservice", "frontend"], root_cause="paymentservice", fault_type="mem",
        propagation_path=["paymentservice", "checkoutservice", "frontend"], evidence_ids=["m-1", "l-1", "t-1"],
        ruled_out=[RuledOut(service="checkoutservice", reason="Lỗi chỉ ở lời gọi tới payment, CPU/memory bình thường",
                            evidence_ids=["t-1"])],
        summary="paymentservice rò rỉ bộ nhớ tới OOMKilled; checkout lỗi khi gọi Charge.",
        references=["rb-02-memory-oom#phan-biet", "re1-ob-0002"],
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
    ]
    rca = RCAResult(
        incident_id=inc_id, mode="live", root_cause="paymentservice", fault_type="mem", confidence="high",
        top5=suspects(("paymentservice", 0.91), ("checkoutservice", 0.42), ("frontend", 0.31),
                      ("currencyservice", 0.08), ("cartservice", 0.05)),
        ranking=run.ranking, evidence=ev, propagation_path=run.propagation_path, ruled_out=run.ruled_out,
        summary=run.summary, references=run.references, citations=cites, runs=[run], cost_usd=0.04, elapsed_s=48.2,
        model="gpt-6-luna",
        recommendation=Recommendation(action="rollout_restart", target="paymentservice",
                                      rationale="Restart giải phóng bộ nhớ trong lúc tìm nguyên nhân rò rỉ"),
        started_at=t(1), finished_at=t(1.8),
    )
    proposal = Proposal(
        id="p_1a2b3c4d", incident_id=inc_id, action="rollout_restart", target="paymentservice", status="pending",
        created_by="agent", rationale="Restart giải phóng bộ nhớ, đưa payment về trạng thái phục vụ trong lúc tìm nguyên nhân rò rỉ",
        dry_run=DryRunResult(ok=True, output="deployment.apps/paymentservice restarted (server dry run)"),
        rollback="Không cần: restart không đổi spec; theo dõi rollout, lỗi thì escalate",
        blast_radius=BlastRadius(services=["checkoutservice", "frontend"], pods=1),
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
        timeline=[
            TimelineEvent(at=t(-1), kind="incident_opened", message="Mở incident từ alertmanager: MemoryNearLimit"),
            TimelineEvent(at=t(-1), kind="alert_firing", message="[alertmanager] MemoryNearLimit paymentservice", alert_id="al_1"),
            TimelineEvent(at=t(0.5), kind="alert_firing", message="[alertmanager] ServiceErrorRateHigh checkoutservice", alert_id="al_2"),
            TimelineEvent(at=t(1), kind="alert_firing", message="[alertmanager] ServiceLatencyHigh frontend", alert_id="al_3"),
            TimelineEvent(at=t(1.8), kind="rca_completed", message="Root cause: paymentservice (mem), confidence high"),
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
        previous_replicas=1, status="draft", created_by="agent",
        rationale="Thêm replica giảm hàng đợi trong lúc độ trễ mạng còn kéo dài",
        dry_run=DryRunResult(ok=True, output="deployment.apps/productcatalogservice scaled (server dry run)"),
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
                "Cần SRE kiểm tra thêm.",
        cost_usd=0.06, elapsed_s=95.4, model="gpt-6-luna", started_at=t(61), finished_at=t(62.6),
    )
    alerts = [alert("5", "ServiceLatencyHigh", "frontend", "warning", "latency", 60, inc_id)]
    return IncidentDetail(
        id=inc_id, status="uncertain", severity="warning", services=["frontend"], root_cause=None, confidence="uncertain",
        alert_ids=["al_5"], opened_at=t(60), last_alert_at=t(60),
        timeline=[TimelineEvent(at=t(60), kind="incident_opened", message="Mở incident từ alertmanager: ServiceLatencyHigh")],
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
        dry_run=DryRunResult(ok=True, output="deployment.apps/cartservice restarted (server dry run)"),
        rollback="Không cần: restart không đổi spec; theo dõi rollout, lỗi thì escalate",
        requester="sre2", approver="lead1", comment="OK", recheck=Recheck(policy="pass", dry_run="pass"),
        execution_output='deployment "cartservice" successfully rolled out',
        created_at=t(-56), submitted_at=t(-55), expires_at=t(-40), decided_at=t(-54), finished_at=t(-53),
    )
    alerts = [alert("6", "ServiceErrorRateHigh", "frontend", "critical", "errors", -59, inc_id, status="resolved")]
    return IncidentDetail(
        id=inc_id, status="resolved", severity="critical", services=["frontend"], root_cause="cartservice",
        confidence="high", alert_ids=["al_6"], opened_at=t(-59), last_alert_at=t(-59), resolved_at=t(-50),
        timeline=[TimelineEvent(at=t(-59), kind="incident_opened", message="Mở incident từ alertmanager: ServiceErrorRateHigh"),
                  TimelineEvent(at=t(-50), kind="incident_resolved", message="Mọi alert đã resolved")],
        alerts=alerts, rca=rca, proposals=[proposal],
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
    records, prev = [], GENESIS_HASH
    for i, (at, actor, action, target, outcome, detail) in enumerate(rows, start=1):
        body = {"id": i, "at": at.isoformat().replace("+00:00", "Z"), "actor": actor, "action": action,
                "target": target, "outcome": outcome, "detail": detail}
        rec = AuditRecord(**body, prev_hash=prev, hash=record_hash(prev, AuditRecord(**body, prev_hash=prev, hash=prev).model_dump(mode="json")))
        records.append(rec)
        prev = rec.hash
    return AuditLog(items=list(reversed(records)), chain_ok=True)


def chaos_status() -> ChaosStatus:
    sc = CHAOS_SCENARIOS[0]
    run = ChaosRun(id="ch_0f1e2d3c", scenario=sc.id, target=sc.target, fault_type=sc.fault_type, started_by="sre1",
                   started_at=t(-2), expires_at=t(8))
    return ChaosStatus(active=run, cooldown_until=t(3))


def summary(d: IncidentDetail) -> Incident:
    return Incident(**d.model_dump(include=set(Incident.model_fields)))


def build() -> dict[str, object]:
    """Tên file → dữ liệu JSON."""
    details = {
        "incident.awaiting_approval": incident_pending(),
        "incident.draft_proposal": incident_draft(),
        "incident.uncertain": incident_uncertain(),
        "incident.resolved": incident_resolved(),
    }
    dump = lambda m: m.model_dump(mode="json")  # noqa: E731
    out: dict[str, object] = {name: dump(d) for name, d in details.items()}
    out["incidents"] = [dump(summary(d)) for d in sorted(details.values(), key=lambda d: d.opened_at, reverse=True)]
    out["me.sre1"] = dump(User(username="sre1", role="sre", display_name="SRE 1"))
    out["me.lead1"] = dump(User(username="lead1", role="lead", display_name="Team Lead"))
    out["chaos.scenarios"] = [dump(s) for s in CHAOS_SCENARIOS]
    out["chaos.status"] = dump(chaos_status())
    out["audit"] = dump(audit_log())
    out["errors"] = {
        code: {"error": {"code": code, "message": msg}}
        for code, msg in [
            ("UNAUTHENTICATED", "Chưa đăng nhập"),
            ("INVALID_CREDENTIALS", "Sai tên đăng nhập hoặc mật khẩu"),
            ("ROLE_FORBIDDEN", "Chỉ Team Lead được duyệt đề xuất"),
            ("SELF_APPROVAL_FORBIDDEN", "Người duyệt phải là Team Lead và khác người gửi"),
            ("ACTION_NOT_ALLOWED", "Hành động ngoài allowlist hoặc ngoài namespace boutique"),
            ("INVALID_STATE", "Đề xuất không ở trạng thái pending"),
            ("PROPOSAL_EXPIRED", "Đề xuất đã quá 15 phút, cần gửi lại"),
            ("CHAOS_ALREADY_RUNNING", "Đang có sự cố khác chạy"),
            ("CHAOS_COOLDOWN", "Mỗi tài khoản chỉ tạo 1 sự cố mỗi 5 phút"),
            ("VALIDATION_ERROR", "body.reason: String should have at least 3 characters"),
            ("NOT_IMPLEMENTED", "Chưa hiện thực, xem ticket MVP-06"),
        ]
    }
    return out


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
