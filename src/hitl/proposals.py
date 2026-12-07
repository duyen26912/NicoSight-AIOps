"""Vòng đời đề xuất (MVP-06): tạo → gửi duyệt → approve / reject / hết hạn → thực thi (MVP-07).

    draft ──submit (SRE)──▶ pending ──approve (Lead ≠ requester)──▶ executing ──▶ executed
      ▲                      │  │                                           ├──▶ rolled_back
      └──── expired ◀──15'───┘  └──reject (Lead, có lý do)──▶ rejected      └──▶ escalated

- DATABASE_URL có giá trị: ProposalRepository (Postgres). ProposalStore giữ cho unit test / offline.
- Mọi hành động, kể cả bị chặn, ghi đúng 1 bản ghi audit (`hitl/audit.py`). Lỗi ném ra là `ProposalError`
  với `audited=True` để tầng API không ghi lần nữa.
- Approve: kiểm lại policy (allowlist + SoD + hạn) và chạy lại dry-run ngay trước khi thực thi; dry-run
  lỗi → `escalated`, không chạy gì. Thực thi (chặn tới 3 phút) chạy nền qua `runner`; approve trả ngay
  `executing`, dashboard poll GET /proposals/{id}.
- Hết hạn tính lười: mỗi lần service được gọi, đề xuất `pending` quá 15 phút chuyển `expired` (+ audit).
- Trạng thái incident đi theo Hình 2 PRD qua `IncidentGateway` (submit → awaiting_approval, approve →
  executing, executed → resolved, rolled_back / escalated → failed, reject → rejected, hết hạn → expired).
- Agent (MVP-04) gọi `create(..., actor="agent")`: chỉ tạo draft, không bao giờ submit / approve.
- G3-20: mỗi lần lưu proposal (`_save`) phát `proposal.updated` cho WebSocket dashboard.
- G5-21: chỉ Incident Commander gửi duyệt được (403 `NOT_COMMANDER`); incident chưa có IC thì người gửi duyệt tự thành
  IC trong cùng khoá (audit submit có `commander_assigned`, timeline `commander_assigned`).
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from contextlib import contextmanager
from datetime import UTC, datetime
from functools import lru_cache
from typing import Protocol

from src.config import get_settings
from src.evidence.known_topology import with_known_edges
from src.evidence.topology import ServiceGraph, build_service_graph
from src.hitl import blast_radius, policy
from src.hitl.audit import AuditLog, get_audit_log
from src.hitl.executor import ActionNotAllowedError, ExecutionResult, Executor, get_executor
from src.hitl.policy import PolicyError
from src.hitl.rollback import rollback_plan
from src.models.proposal import BlastRadius, DryRunResult, Proposal, ProposalCreate, Recheck
from src.services import events
from src.services.db import ProposalRepository, get_database
from src.services.rejection_memory import RejectionMemory, build_record

logger = logging.getLogger("itops.hitl.proposals")

# Trạng thái incident theo trạng thái đề xuất (PRD Hình 2).
INCIDENT_STATUS_FOR = {
    "pending": "awaiting_approval",
    "executing": "executing",
    "executed": "resolved",
    "rolled_back": "failed",
    "escalated": "failed",
    "rejected": "rejected",
    "expired": "expired",
}
CLOSED_INCIDENT = frozenset({"resolved"})


class ProposalError(Exception):
    """Lỗi nghiệp vụ đã được ghi audit. API map sang `{"error": {"code", "message"}}`."""

    audited = True

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class IncidentGateway(Protocol):
    def incident_status(self, incident_id: str) -> str | None:
        """Trạng thái incident; None nếu không tồn tại."""
        ...

    def apply_proposal_event(self, incident_id: str, status: str | None, kind: str, message: str) -> None: ...


Runner = Callable[[Callable[[], None]], None]


class RejectionSink(Protocol):
    """Memory lý do reject (G4-10, `src/services/rejection_memory.RejectionMemory`). `save` không raise, trả trạng thái
    ghi vào audit: saved | exists | skipped_leak | error."""

    def save(self, record) -> str: ...


def thread_runner(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="proposal-exec", daemon=True).start()


def _now() -> datetime:
    return datetime.now(UTC)


class ProposalStore:
    """In-memory, có lock. Hàm đọc trả bản sao."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._items: dict[str, Proposal] = {}

    def put(self, p: Proposal) -> None:
        with self._lock:
            self._items[p.id] = p.model_copy(deep=True)

    def get(self, proposal_id: str) -> Proposal | None:
        with self._lock:
            p = self._items.get(proposal_id)
            return p.model_copy(deep=True) if p else None

    def all(self) -> list[Proposal]:
        with self._lock:
            return [p.model_copy(deep=True) for p in self._items.values()]


class ProposalService:
    def __init__(
        self,
        *,
        audit: AuditLog | None = None,
        executor: Executor | None = None,
        incidents: IncidentGateway | None = None,
        store: ProposalStore | ProposalRepository | None = None,
        clock: Callable[[], datetime] = _now,
        runner: Runner = thread_runner,
        memory: RejectionSink | None = None,
        topology: Callable[[], ServiceGraph | None] | None = None,
    ):
        # `is None` (không dùng `or`): AuditLog rỗng có len 0 nên bị coi là falsy.
        self.audit = audit if audit is not None else get_audit_log()
        self.executor = executor if executor is not None else get_executor()
        self.incidents = incidents
        self.store = store if store is not None else ProposalStore()
        self._clock = clock
        self._runner = runner
        self.memory = memory  # G4-10: lưu lý do reject vào kho tri thức (None = không lưu, vd. chạy không DB)
        # G5-35: topology live (đã bù cạnh tĩnh) cho blast radius; None / lỗi → chỉ call graph tĩnh của app profile.
        self.topology = topology
        self._lock = threading.RLock()

    @contextmanager
    def _guard(self):
        if isinstance(self.store, ProposalRepository):
            with self.store.transaction():
                with self._lock:
                    yield
        else:
            with self._lock:
                yield

    # ---------------- helpers ----------------
    def _save(self, p: Proposal) -> None:
        """Điểm lưu duy nhất của proposal + phát `proposal.updated` (G3-20). DB: pg_notify cùng transaction với lần
        ghi (và với audit / incident khi đang trong `_guard`), nên rollback thì dashboard không nhận sự kiện."""
        if isinstance(self.store, ProposalRepository):
            with self.store.transaction():
                self.store.put(p)
                events.publish("proposal.updated", p.incident_id, proposal_id=p.id, database=self.store.database)
        else:
            self.store.put(p)
            events.publish("proposal.updated", p.incident_id, proposal_id=p.id)

    def _fail(
        self, actor: str, role: str | None, action: str, target: str | None, e: PolicyError | ProposalError, **detail
    ) -> ProposalError:
        self.audit.append(actor, action, target, "blocked", {"code": e.code, "message": e.message, **detail}, role=role)
        return ProposalError(e.status, e.code, e.message)

    def _load(self, actor: str, role: str | None, action: str, proposal_id: str) -> Proposal:
        p = self.store.get(proposal_id)
        if p is None:
            raise self._fail(actor, role, action, proposal_id, ProposalError(404, "NOT_FOUND", "Đề xuất không tồn tại"))
        return p

    def _incident_event(self, p: Proposal, kind: str, message: str) -> None:
        if self.incidents is None:
            return
        try:
            self.incidents.apply_proposal_event(p.incident_id, INCIDENT_STATUS_FOR.get(p.status), kind, message)
        except Exception:  # cập nhật incident lỗi không được làm hỏng quyết định đã ghi audit
            if isinstance(self.store, ProposalRepository):
                raise  # DB: proposal + audit + incident must commit or roll back together
            logger.exception("Không cập nhật được incident %s theo đề xuất %s", p.incident_id, p.id)

    def _incident_rca(self, incident_id: str):
        getter = getattr(self.incidents, "incident_rca", None)
        try:
            return getter(incident_id) if getter else None
        except Exception:  # thiếu RCA chỉ làm memory nghèo hơn, không chặn reject
            logger.exception("Không đọc được RCA của incident %s", incident_id)
            return None

    def _ensure_commander(self, incident_id: str, actor: str) -> bool:
        """Chỉ Incident Commander gửi duyệt (G5-21): IC khác → PolicyError 403 NOT_COMMANDER; chưa có IC → giao cho
        `actor`. Trả True khi vừa giao. Gateway không hỗ trợ (test cũ / không có incident service) → bỏ qua."""
        ensure = getattr(self.incidents, "ensure_commander", None)
        return bool(ensure(incident_id, actor)) if ensure is not None else False

    def _blast_graph(self) -> tuple[ServiceGraph, bool]:
        """(graph, có phải topology live). Lỗi / không có provider → call graph tĩnh của app profile."""
        if self.topology is not None:
            try:
                graph = self.topology()
                if graph is not None and graph.edges:
                    return graph, True
            except Exception as e:
                logger.warning("Không đọc được topology live cho blast radius: %s", e)
        return with_known_edges(build_service_graph([], include_root=False)), False

    _NO_DEPLOYMENT = object()  # đọc Deployment lỗi (khác None = executor không có deployment_info)

    def _deployment(self, target: str):
        """Deployment hiện tại (replicas, strategy...), None nếu executor không đọc được loại này, `_NO_DEPLOYMENT` nếu
        đọc lỗi. Lỗi đọc không chặn tạo / gửi đề xuất."""
        info = getattr(self.executor, "deployment_info", None)
        if info is None:
            return None
        try:
            return info(target)
        except Exception:
            logger.exception("Không đọc được Deployment %s", target)
            return self._NO_DEPLOYMENT

    def _blast_radius(self, p: Proposal, graph: tuple[ServiceGraph, bool], dep=None) -> BlastRadius | None:
        """G5-35: chỉ thông tin cho người duyệt. Mọi lỗi → None (card ghi "chưa ước lượng"), không chặn tạo đề xuất.
        G6-17: ghi `computed_at` để người duyệt biết số liệu của lúc nào."""
        try:
            dep = dep if dep is not None else self._deployment(p.target)
            if dep is self._NO_DEPLOYMENT:
                return None
            br = blast_radius.estimate(p, graph[0], dep, self.store.all(), live_topology=graph[1])
            return br.model_copy(update={"computed_at": self._clock()}) if br is not None else None
        except Exception:
            logger.exception("Không tính được blast radius cho đề xuất %s", p.id)
            return None

    def _dry_run(self, p: Proposal, phase: str) -> DryRunResult:
        """Dry-run của executor, kèm thời điểm và giai đoạn (G6-17)."""
        return self.executor.dry_run(p).model_copy(update={"at": self._clock(), "phase": phase})

    def _incident_status(self, incident_id: str) -> str | None:
        return self.incidents.incident_status(incident_id) if self.incidents else "new"

    def expire_due(self) -> list[Proposal]:
        """Chuyển các đề xuất pending quá hạn sang expired (actor `system`)."""
        now = self._clock()
        expired = []
        with self._guard():
            for p in self.store.all():
                if policy.is_expired(p, now):
                    p.status = "expired"
                    p.finished_at = now
                    self._save(p)
                    self.audit.append("system", "proposal.expire", p.id, "ok", {"incident_id": p.incident_id})
                    expired.append(p)
            for p in expired:
                self._incident_event(p, "proposal_expired", f"Đề xuất {p.id} hết hạn chờ duyệt")
        return expired

    # ---------------- đọc ----------------
    def get(self, proposal_id: str) -> Proposal | None:
        self.expire_due()
        return self.store.get(proposal_id)

    def list_submitted(self, limit: int = 500) -> list[Proposal]:
        """Trang Phê duyệt: đề xuất đã (từng) gửi duyệt, gửi gần nhất trước. Bản nháp không tính. Chạy `expire_due`
        trước nên đề xuất quá hạn đọc ra đúng là `expired` (và phát sự kiện)."""
        self.expire_due()
        items = [p for p in self.store.all() if p.submitted_at is not None]
        return sorted(items, key=lambda p: p.submitted_at, reverse=True)[: max(0, limit)]

    def list_for_incident(self, incident_id: str) -> list[Proposal]:
        self.expire_due()
        items = [p for p in self.store.all() if p.incident_id == incident_id]
        return sorted(items, key=lambda p: p.created_at, reverse=True)

    # ---------------- tạo ----------------
    def create(
        self, incident_id: str, body: ProposalCreate, actor: str, role: str | None = None, rationale: str = "",
        expected_from_revision: int | None = None, evidence_ids: list[str] | None = None,
        diagnosed_at: datetime | None = None,
    ) -> Proposal:
        """`expected_from_revision` (chỉ agent, rollout_undo): revision của thay đổi agent trích làm căn cứ. Deployment
        không còn ở revision đó (đã có thay đổi khác, vd. bản undo HITL) → dry-run lỗi, không gửi duyệt được (G5-28)."""
        graph = self._blast_graph()  # đọc Prometheus NGOÀI lock / transaction DB
        with self._guard():
            return self._create(incident_id, body, actor, role, rationale, expected_from_revision, graph,
                                evidence_ids=evidence_ids, diagnosed_at=diagnosed_at)

    def _create(
        self, incident_id: str, body: ProposalCreate, actor: str, role: str | None = None, rationale: str = "",
        expected_from_revision: int | None = None, graph: tuple[ServiceGraph, bool] | None = None,
        evidence_ids: list[str] | None = None, diagnosed_at: datetime | None = None,
    ) -> Proposal:
        action = "proposal.create"
        self.expire_due()
        try:
            policy.check_create(actor, role or "")
            status = self._incident_status(incident_id)
            if status is None:
                raise ProposalError(404, "NOT_FOUND", "Incident không tồn tại")
            if status in CLOSED_INCIDENT:
                raise ProposalError(409, "INVALID_STATE", f"Incident đã {status}, không tạo đề xuất mới")
            policy.check_action(body)
        except (PolicyError, ProposalError) as e:
            raise self._fail(actor, role, action, incident_id, e, request=body.model_dump()) from e

        p = Proposal(
            **body.model_dump(),
            incident_id=incident_id,
            created_by=actor,
            rationale=rationale[:2000],
            created_at=self._clock(),
            evidence_ids=list(dict.fromkeys(evidence_ids or [])),
            diagnosed_at=diagnosed_at,
        )
        dep = self._deployment(p.target)
        if p.action == "scale" and dep is not None and dep is not self._NO_DEPLOYMENT:
            p.current_replicas = getattr(dep, "replicas", None)  # G6-17: người duyệt thấy "N → M", rollback có số
        try:
            if p.action == "delete_pod" and p.pod is None:
                p.pod = self.executor.select_pod(p.target)  # chốt pod lúc tạo: người duyệt thấy đúng pod bị xoá
            plan = self.executor.undo_plan(p.target) if p.action == "rollout_undo" else None
            if plan is not None:  # G5-27: chốt revision lúc tạo, người duyệt thấy đúng "rev N → M" + diff
                p.from_revision, p.revision, p.undo_diff = plan.from_revision, plan.revision, plan.diff
            p.rollback = rollback_plan(p.action, p.target, previous_replicas=p.current_replicas, pod=p.pod,
                                       from_revision=p.from_revision)
            if p.action == "delete_pod" and p.pod is None:  # không có pod để xoá: không gửi duyệt được
                p.dry_run = DryRunResult(ok=False, output=f"Deployment {p.target} không có pod nào để xoá")
            elif p.action == "rollout_undo" and plan is None:
                p.dry_run = DryRunResult(ok=False, output=f"Deployment {p.target} không có revision trước để quay về")
            elif (p.action == "rollout_undo" and expected_from_revision is not None
                  and p.from_revision != expected_from_revision):
                p.dry_run = DryRunResult(ok=False, output=(
                    f"Deployment {p.target} đang ở revision {p.from_revision}, nhưng thay đổi được trích làm căn cứ là "
                    f"revision {expected_from_revision}: đã có thay đổi mới hơn, undo lúc này không hoàn tác thay đổi đó"))
            else:
                p.dry_run = self._dry_run(p, "create")
            if p.dry_run.at is None:  # các nhánh không gọi executor vẫn ghi lúc kiểm
                p.dry_run = p.dry_run.model_copy(update={"at": self._clock(), "phase": "create"})
        except ActionNotAllowedError as e:  # executor kiểm allowlist lần nữa
            raise self._fail(actor, role, action, incident_id, PolicyError(403, "ACTION_NOT_ALLOWED", str(e))) from e
        p.blast_radius = self._blast_radius(p, graph or self._blast_graph(), dep)
        self._save(p)
        self.audit.append(
            actor,
            action,
            p.id,
            "ok",
            {
                "incident_id": incident_id,
                "action": p.action,
                "target": p.target,
                "replicas": p.replicas,
                "pod": p.pod,
                "from_revision": p.from_revision,
                "revision": p.revision,
                "expected_from_revision": expected_from_revision,
                "dry_run_ok": p.dry_run.ok,
            },
            role=role,
        )
        self._incident_event(p, "proposal_created", f"{actor} tạo đề xuất {p.action} {p.target} ({p.id})")
        return p

    # ---------------- gửi duyệt ----------------
    def submit(self, proposal_id: str, actor: str, role: str | None) -> Proposal:
        action = "proposal.submit"
        self.expire_due()
        graph = self._blast_graph()  # G6-17: tính lại blast radius lúc gửi duyệt; đọc Prometheus NGOÀI lock
        with self._guard():
            p = self._load(actor, role, action, proposal_id)
            try:
                policy.check_submit(actor, role or "", p)
                policy.check_ready(p)  # G4-16 / G5-27: allowlist mới + delete_pod đã chốt pod / undo đã chốt revision
                if self._incident_status(p.incident_id) in CLOSED_INCIDENT:
                    raise ProposalError(409, "INVALID_STATE", "Incident đã đóng")
                # G5-21: kiểm cuối vì có thể đổi incident (chưa có IC → người gửi thành IC, compare-and-set).
                commander_assigned = self._ensure_commander(p.incident_id, actor)
            except (PolicyError, ProposalError) as e:
                raise self._fail(actor, role, action, p.id, e, status=p.status) from e
            now = self._clock()
            resubmit = p.status == "expired"
            p.status = "pending"
            p.requester = actor
            p.submitted_at = now
            p.expires_at = now + policy.APPROVAL_TTL
            p.approver = p.comment = p.decided_at = p.finished_at = None
            p.blast_radius = self._blast_radius(p, graph) or p.blast_radius  # lỗi tính lại → giữ bản cũ (có computed_at)
            self._save(p)
            self.audit.append(
                actor,
                action,
                p.id,
                "ok",
                {
                    "incident_id": p.incident_id,
                    "expires_at": p.expires_at.isoformat(),
                    "resubmit": resubmit,
                    "commander_assigned": commander_assigned,
                },
                role=role,
            )
            self._incident_event(p, "proposal_submitted", f"{actor} gửi duyệt {p.action} {p.target} ({p.id})")
        return p

    # ---------------- approve ----------------
    def approve(self, proposal_id: str, actor: str, role: str | None, comment: str | None = None) -> Proposal:
        action = "proposal.approve"
        self.expire_due()
        with self._guard():
            p = self._load(actor, role, action, proposal_id)
            now = self._clock()
            try:
                policy.check_decide(actor, role or "", p, now, verb="duyệt")
            except PolicyError as e:
                raise self._fail(actor, role, action, p.id, e, status=p.status, requester=p.requester) from e
            try:
                policy.check_ready(p)  # recheck allowlist ngay trước khi chạy
            except PolicyError as e:
                # G6-17: dry-run chưa chạy (policy chặn trước) → not_run, lý do lưu ngay trên đề xuất
                p.recheck = Recheck(policy="fail", dry_run="not_run", reason=str(e))
                self._save(p)
                raise self._fail(actor, role, action, p.id, e, recheck="policy") from e
            # Giữ chỗ trước khi nhả lock: hai Team Lead bấm cùng lúc thì người sau nhận 409.
            p.status = "executing"
            p.approver = actor
            p.comment = comment
            p.decided_at = now
            self._save(p)

        try:
            dry = self._dry_run(p, "recheck")
        except ActionNotAllowedError as e:
            dry = None
            dry_error = str(e)
        else:
            dry_error = None if dry.ok else dry.output

        with self._guard():
            p = self.store.get(proposal_id) or p
            if dry is None or not dry.ok:
                # Executor từ chối (lớp allowlist thứ hai) → policy fail, dry-run chưa chạy; dry-run lỗi → pass / fail
                p.recheck = Recheck(policy="pass" if dry is not None else "fail",
                                    dry_run="fail" if dry is not None else "not_run", reason=dry_error)
                if dry is not None:
                    p.dry_run = dry
                p.status = "escalated"
                p.error = f"Dry-run lại trước khi chạy thất bại: {dry_error}"
                p.finished_at = self._clock()
                self._save(p)
                self.audit.append(
                    actor,
                    action,
                    p.id,
                    "blocked",
                    {"code": "DRY_RUN_FAILED", "message": p.error, "requester": p.requester},
                    role=role,
                )
                event = ("execution_finished", f"Không thực thi {p.id}: dry-run lại thất bại, cần người xử lý")
            else:
                p.recheck = Recheck(policy="pass", dry_run="pass")
                p.dry_run = dry
                self._save(p)
                self.audit.append(
                    actor,
                    action,
                    p.id,
                    "ok",
                    {"requester": p.requester, "comment": comment, "recheck": p.recheck.model_dump()},
                    role=role,
                )
                event = ("proposal_approved", f"{actor} duyệt {p.action} {p.target} ({p.id}), đang thực thi")
            self._incident_event(p, *event)
        if p.status == "executing":
            self._runner(lambda: self._execute(proposal_id))
        return p

    def _execute(self, proposal_id: str) -> None:
        p = self.store.get(proposal_id)
        if p is None or p.status != "executing":
            return
        try:
            result = self.executor.execute(p)
        except Exception as e:  # executor không được làm treo đề xuất ở executing
            logger.exception("executor lỗi với %s", proposal_id)
            result = ExecutionResult("escalated", f"Executor lỗi: {e}", error=str(e)[:500], finished_at=self._clock())
        with self._guard():
            p = self.store.get(proposal_id) or p
            p.status = result.status
            p.execution_output = result.output
            p.error = result.error
            p.previous_replicas = (
                result.previous_replicas if result.previous_replicas is not None else p.previous_replicas
            )
            p.finished_at = result.finished_at or self._clock()
            self._save(p)
            self.audit.append(
                "system",
                "executor.run",
                p.id,
                "ok" if result.status == "executed" else "error",
                {
                    "status": result.status,
                    "action": p.action,
                    "target": p.target,
                    "replicas": p.replicas,
                    "pod": p.pod,
                    "from_revision": p.from_revision,
                    "revision": p.revision,
                    "previous_replicas": p.previous_replicas,
                    "approver": p.approver,
                    "output": result.output[:500],
                    "error": result.error,
                },
            )
            self._incident_event(p, "execution_finished", f"{p.action} {p.target}: {result.status}. {result.output}")

    # ---------------- reject ----------------
    def reject(self, proposal_id: str, actor: str, role: str | None, reason: str) -> Proposal:
        action = "proposal.reject"
        self.expire_due()
        with self._guard():
            p = self._load(actor, role, action, proposal_id)
            now = self._clock()
            try:
                policy.check_decide(actor, role or "", p, now, verb="từ chối")
                if len((reason or "").strip()) < 3:
                    raise PolicyError(422, "VALIDATION_ERROR", "Bắt buộc ghi lý do từ chối (ít nhất 3 ký tự)")
            except PolicyError as e:
                raise self._fail(actor, role, action, p.id, e, status=p.status) from e
            p.status = "rejected"
            p.approver = actor
            p.reject_reason = reason.strip()
            p.decided_at = p.finished_at = now
            self._save(p)
            # G4-10: lý do vào memory (kho tri thức, nguồn `rejection`) cùng transaction, trong savepoint.
            detail = {"reason": p.reject_reason, "requester": p.requester}
            if self.memory is not None:
                record = build_record(p, self._incident_rca(p.incident_id), rejected_by=actor, at=now)
                detail["memory"] = {"id": record.id, "status": self.memory.save(record)}
            self.audit.append(actor, action, p.id, "ok", detail, role=role)
            self._incident_event(p, "proposal_rejected", f"{actor} từ chối {p.id}: {p.reject_reason}")
        return p


# ---------------- instance dùng chung ----------------
class _IncidentServiceGateway:
    def __init__(self, svc) -> None:
        self._svc = svc

    def incident_status(self, incident_id: str) -> str | None:
        inc = self._svc.get_incident(incident_id)
        return inc.status if inc else None

    def apply_proposal_event(self, incident_id: str, status: str | None, kind: str, message: str) -> None:
        self._svc.apply_proposal_event(incident_id, status, kind, message)

    def incident_rca(self, incident_id: str):
        inc = self._svc.get_incident(incident_id)
        return inc.rca if inc else None

    def ensure_commander(self, incident_id: str, actor: str) -> bool:
        def check(inc) -> None:
            policy.check_submit_commander(actor, inc.commander)

        res = self._svc.change_commander(
            incident_id, check, actor, "commander_assigned", f"{actor} tự nhận Incident Commander khi gửi duyệt đề xuất"
        )
        return bool(res and res[1])


@lru_cache
def get_proposal_service() -> ProposalService:
    """Service của tiến trình. Test thay bằng `app.dependency_overrides[get_proposal_service]`."""
    from src.services.incident_service import get_incident_service, live_topology

    settings = get_settings()
    topology = live_topology if settings.datasource_mode == "live" else None  # G5-35: blast radius
    if not settings.database_url:
        return ProposalService(incidents=_IncidentServiceGateway(get_incident_service()), topology=topology)
    database = get_database(settings.database_url)
    return ProposalService(incidents=_IncidentServiceGateway(get_incident_service()), store=ProposalRepository(database),
                           memory=RejectionMemory(database), topology=topology)
