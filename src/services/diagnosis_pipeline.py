"""Pipeline tự động (MVP-04): incident mới → chẩn đoán nền → đề xuất `draft`.

    webhook alert ─▶ IncidentService.ingest ─(created)─▶ DiagnosisPipeline.trigger ─▶ incident `diagnosing`
      ─▶ [nền] diagnose() (BARO MVP-08 + agent MVP-03) ─▶ IncidentService.finish_diagnosis (lưu `rca`)
      ─▶ có `rca.recommendation` → ProposalService.create(actor="agent") → `draft` + dry-run ─▶ `awaiting_approval`
      ─▶ không có đề xuất (uncertain, hoặc kết luận nhưng không có hành động hợp lệ) ─▶ `uncertain` (giao SRE)
         Kết luận chắc mà không có đề xuất thì `rca.no_action` nói vì sao (G5-19; policy chặn → `policy_blocked`).

- Chống chạy trùng: `IncidentService.start_diagnosis` đổi sang `diagnosing` dưới lock; alert mới gộp vào
  incident đang `diagnosing` không mở lần chạy thứ hai (chỉ incident vừa `created` mới tự chạy).
- `POST /incidents/{id}/diagnose` gọi `trigger` lần nữa: 409 khi đang diagnosing / executing / đã resolved.
- Kết quả cũ (có lần chẩn đoán mới hơn) bị bỏ nhờ `generation`. Trong lúc chẩn đoán incident có thể đã
  resolved hoặc SRE đã tự gửi duyệt đề xuất: pipeline vẫn lưu `rca` nhưng không ghi đè trạng thái.
- Agent chỉ tạo `draft`; gửi duyệt / approve luôn là người (policy ở `src/hitl/`).
- Chạy nền bằng thread daemon (như executor của MVP-06): webhook trả ngay, `diagnose()` chặn tới
  `DiagnoseConfig.timeout_s`. Không có datasource (`DATASOURCE_MODE=none`) thì không tự chạy.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache

from src.datasources.base import DataSource, TimeWindow
from src.models.incident import Alert, Incident, utcnow
from src.models.proposal import ProposalCreate
from src.models.rca import NoAction, RCAResult
from src.services import agent_trace, llm_usage, tracing
from src.services.incident_service import IncidentService

logger = logging.getLogger("itops.diagnosis")

AGENT_ACTOR = "agent"  # trùng `hitl.policy.AGENT_ACTOR`
# Nhìn lùi trước lúc mở incident: BARO cần đoạn "trước" để so (MVP-08), alert thường bắn sau lỗi vài phút.
LOOKBACK_BEFORE_OPEN = timedelta(minutes=10)
MAX_WINDOW = timedelta(minutes=60)
# DoD < 3 phút tính từ lúc mở incident. Ranking chạy trước investigator và không nằm trong budget này: lần
# chẩn đoán treo được watchdog của IncidentService (`stale_diagnosis_s`) cho chạy lại.
DEADLINE_FROM_OPEN_S = 170.0
MIN_TIMEOUT_S = 30.0
DEFAULT_TIMEOUT_S = 150.0

Runner = Callable[[Callable[[], None]], None]
DiagnoseFn = Callable[..., RCAResult]  # (ds, *, incident_id, window, alerts) → RCAResult, đồng bộ


def thread_runner(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="diagnose", daemon=True).start()


def run_diagnose(
    ds: DataSource, *, incident_id: str, window: TimeWindow, alerts: list[Alert], timeout_s: float
) -> RCAResult:
    """Gọi `agents.diagnose` thật (live) trong event loop riêng của thread nền.

    Không dùng `asyncio.run`: khi thoát nó chờ executor mặc định tới 300s, nên một `asyncio.to_thread`
    (thu thập bằng chứng) bị treo giữ incident ở diagnosing quá `timeout_s`. Executor riêng, thoát không chờ.
    """
    from src.agents.diagnose import DiagnoseConfig, diagnose

    loop = asyncio.new_event_loop()
    executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="diagnose-io")
    loop.set_default_executor(executor)
    try:
        return loop.run_until_complete(
            diagnose(
                ds,
                incident_id=incident_id,
                mode="live",
                window=window,
                alerts=alerts,
                config=DiagnoseConfig.from_settings(timeout_s=timeout_s),
            )
        )
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
        loop.close()


def diagnose_timeout(inc: Incident, now: datetime) -> float:
    """Budget investigator: phần còn lại tới mốc 170s kể từ lúc mở incident (ít nhất 30s); chạy lại về sau: 150s."""
    elapsed = (now - inc.opened_at).total_seconds()
    if elapsed > DEADLINE_FROM_OPEN_S:
        return DEFAULT_TIMEOUT_S
    return min(DEFAULT_TIMEOUT_S, max(MIN_TIMEOUT_S, DEADLINE_FROM_OPEN_S - elapsed))


def incident_window(inc: Incident, ds_window: TimeWindow) -> TimeWindow:
    """Cửa sổ neo vào incident, không vào lúc gọi: từ `opened_at − 10'`, dài ít nhất bằng cửa sổ mặc định của
    datasource, tối đa 60'. Incident mới thì `end` = bây giờ; chạy lại sau 2 giờ vẫn nhìn đúng lúc lỗi."""
    now = ds_window.end
    start = inc.opened_at - LOOKBACK_BEFORE_OPEN
    end = min(now, max(inc.last_alert_at, start + ds_window.duration), start + MAX_WINDOW)
    if end <= start:  # đồng hồ lệch: opened_at ở tương lai
        return ds_window
    return TimeWindow(start=start, end=end)


@dataclass
class TriggerResult:
    outcome: str  # started | not_found | busy | closed | pending_proposal | no_datasource | error
    incident: Incident | None = None


class DiagnosisPipeline:
    def __init__(
        self,
        incidents: IncidentService,
        proposals,  # hitl.proposals.ProposalService (không import ở đây để test nhẹ)
        datasource_factory: Callable[[], DataSource | None],
        *,
        diagnose_fn: DiagnoseFn = run_diagnose,
        runner: Runner = thread_runner,
    ):
        self.incidents = incidents
        self.proposals = proposals
        self._ds_factory = datasource_factory
        self._diagnose = diagnose_fn
        self._runner = runner

    # ---------------- vào ----------------
    def on_incident_created(self, incident_id: str) -> TriggerResult:
        """Gọi sau `ingest` trả `created`. Không có datasource thì để incident ở `new` (không lỗi)."""
        return self.trigger(incident_id, "Tự chẩn đoán incident mới", auto=True)

    def trigger(self, incident_id: str, reason: str, *, auto: bool = False) -> TriggerResult:
        ds = None
        try:
            ds = self._ds_factory()
        except Exception as e:  # dựng datasource lỗi: vẫn chạy để incident kết thúc ở uncertain/error
            logger.warning("Không dựng được datasource: %s", e)
            if auto:
                return TriggerResult("no_datasource")
        if ds is None and auto:
            return TriggerResult("no_datasource")
        if not auto and self._has_pending_proposal(incident_id):
            # Đề xuất đang chờ Team Lead: chẩn đoán lại có thể đổi incident sang uncertain hoặc thêm draft khác.
            return TriggerResult("pending_proposal", self.incidents.get_incident(incident_id))
        start = self.incidents.start_diagnosis(incident_id, reason)
        if start.outcome != "started":
            return TriggerResult(start.outcome, start.incident)
        logger.info("Chẩn đoán %s (lần %d): %s", incident_id, start.generation, reason)
        try:
            self._runner(lambda: self._run(incident_id, start.generation, start.incident, start.alerts, ds))
        except Exception:  # không mở được thread: trả incident về uncertain thay vì kẹt diagnosing
            logger.exception("Không chạy được chẩn đoán nền cho %s", incident_id)
            self.incidents.set_diagnosis_status(
                incident_id, start.generation, "uncertain", "Giao SRE: không khởi động được chẩn đoán"
            )
            return TriggerResult("error", start.incident)
        return TriggerResult("started", start.incident)

    def _has_pending_proposal(self, incident_id: str) -> bool:
        return any(p.status == "pending" for p in self.proposals.list_for_incident(incident_id))

    # ---------------- nền ----------------
    def _run(self, incident_id: str, gen: int, inc: Incident, alerts: list[Alert], ds: DataSource | None) -> None:
        # Langfuse (G3-14): một trace bao cả chẩn đoán lẫn tạo đề xuất, session = incident id. `diagnose()` chạy
        # trong event loop riêng của thread này; task của loop copy context hiện tại nên span của nó nằm trong trace.
        # Sổ chi phí (G5-02): mọi lượt gọi model trong lần chẩn đoán này ghi component rca + incident + lượt.
        # Sổ quá trình chẩn đoán (G5-30): mọi span bên trong là một bước của lần `gen`, tab "Quá trình chẩn đoán".
        with llm_usage.usage_scope("rca", incident_id=incident_id, request_id=f"{incident_id}:{gen}"), \
                agent_trace.run_scope(incident_id, gen), \
                tracing.diagnosis_trace(
            incident_id, mode="live", name="incident", as_type="chain",
            metadata={"generation": gen, "alerts": len(alerts)},
            input={"incident_id": incident_id, "generation": gen, "alerts": [a.name for a in alerts][:20]},
        ) as trace:
            try:
                rca = self._diagnose_safe(incident_id, inc, alerts, ds)
                if rca.trace_id is None:  # không qua diagnose() (thiếu datasource / lỗi lọt ra): vẫn link trace
                    rca = rca.model_copy(update=tracing.current_trace_ref())
                if self.incidents.finish_diagnosis(incident_id, gen, rca) != "diagnosing":
                    trace.update(output={"outcome": "stale"})
                    return  # kết quả cũ, hoặc incident đã đổi trạng thái trong lúc chẩn đoán
                proposal = self._propose(incident_id, rca)
                if proposal is not None:
                    self.incidents.set_diagnosis_status(incident_id, gen, "awaiting_approval")
                    trace.update(output={"outcome": "awaiting_approval", "proposal": proposal.id,
                                         "cost_usd": rca.cost_usd})
                else:
                    no_action = rca.no_action
                    if not rca.is_uncertain and no_action is None:  # policy chặn gợi ý (đã ghi audit) / RCA thiếu cả hai
                        no_action = self._fallback_no_action(rca)
                        self.incidents.attach_no_action(incident_id, gen, no_action)
                    # Phương án A (G5-19): vẫn status `uncertain` (9 trạng thái PRD), message + rca.no_action phân biệt.
                    why = (
                        "kết luận uncertain" if rca.is_uncertain
                        else f"đã xác định nguyên nhân, không có thao tác an toàn ({no_action.reason})"
                    )
                    self.incidents.set_diagnosis_status(incident_id, gen, "uncertain", f"Giao SRE: {why}")
                    trace.update(output={"outcome": "uncertain", "why": why, "cost_usd": rca.cost_usd})
            except Exception:  # không bao giờ để incident kẹt ở diagnosing
                logger.exception("Pipeline chẩn đoán %s lỗi", incident_id)
                self.incidents.set_diagnosis_status(incident_id, gen, "uncertain", "Giao SRE: pipeline chẩn đoán lỗi")
                trace.update(output={"outcome": "error"}, level="ERROR")

    def _diagnose_safe(self, incident_id: str, inc: Incident, alerts: list[Alert], ds: DataSource | None) -> RCAResult:
        now = utcnow()
        if ds is None:
            return RCAResult(
                incident_id=incident_id,
                mode="live",
                uncertain_reason="error",
                summary="Chưa cấu hình datasource (DATASOURCE_MODE=none).",
                finished_at=now,
            )
        try:
            window = incident_window(inc, ds.window())
            timeout_s = diagnose_timeout(inc, now)
            recorder = _recorder(ds)
            rca = self._diagnose(
                recorder or ds, incident_id=incident_id, window=window, alerts=alerts, timeout_s=timeout_s
            )
            if recorder is not None:
                _save_recording(recorder, incident_id=incident_id, window=window, alerts=alerts, rca=rca, inc=inc)
            return rca
        except Exception as e:  # diagnose() tự bắt lỗi nghiệp vụ; đây là lỗi lọt ra ngoài
            logger.exception("diagnose() lỗi với %s", incident_id)
            return RCAResult(
                incident_id=incident_id,
                mode="live",
                uncertain_reason="error",
                summary=f"Chẩn đoán lỗi: {e}"[:500],
                finished_at=utcnow(),
            )

    @staticmethod
    def _fallback_no_action(rca: RCAResult) -> NoAction:
        """Kết luận chắc mà không thành đề xuất: có gợi ý → policy đã chặn; không gợi ý → no_safe_action."""
        rec = rca.recommendation
        if rec is None:
            return NoAction(reason="no_safe_action", source="system",
                            explanation="Agent không đề xuất thao tác nào trong allowlist cho nguyên nhân này. SRE xử lý tiếp.")
        return NoAction(
            reason="policy_blocked", source="system",
            explanation=f"Agent gợi ý {rec.action} {rec.target} nhưng policy chặn khi tạo đề xuất (xem audit log)."[:500],
            suggested_steps=["Xem audit log để biết luật nào chặn",
                             "SRE chọn thao tác khác trong allowlist hoặc xử lý thủ công"],
        )

    def _propose(self, incident_id: str, rca: RCAResult):
        rec = rca.recommendation
        if rca.is_uncertain or rec is None:
            return None
        with tracing.observe("propose", as_type="tool", input=rec.model_dump()) as sp:
            proposal, outcome = self._propose_inner(incident_id, rca, rec)
            out = {"outcome": outcome}
            if proposal is not None:
                out |= {"proposal": proposal.id, "status": proposal.status,
                        "dry_run": proposal.dry_run.model_dump() if proposal.dry_run else None}
            sp.update(output=out, level="WARNING" if outcome == "blocked" else "DEFAULT")
            return proposal

    def _propose_inner(self, incident_id: str, rca: RCAResult, rec):
        body = ProposalCreate(action=rec.action, target=rec.target, replicas=rec.replicas)
        # Chẩn đoán lại ra cùng hành động: dùng lại đề xuất còn sống, không tạo bản trùng.
        for p in self.proposals.list_for_incident(incident_id):
            if (p.action, p.target, p.replicas) == (body.action, body.target, body.replicas) and p.status in (
                "draft",
                "pending",
            ):
                return p, "reused"
        # G6-17: rationale chỉ là lý do của hành động (kết luận, độ tin cậy đã hiện riêng trên UI); căn cứ là ID bằng
        # chứng đã qua Verifier của kết luận (rollout_undo: thay đổi c-N được trích) + lúc chẩn đoán xong.
        rationale = rec.rationale or rca.summary
        kept = {e.id for e in rca.evidence}
        cited = rca.runs[0].evidence_ids if rca.runs else []
        change = getattr(rec, "change_evidence_id", None)
        basis = ([change] if change else []) + [i for i in cited if i in kept]
        try:
            created = self.proposals.create(incident_id, body, actor=AGENT_ACTOR, role=None, rationale=rationale,
                                            expected_from_revision=getattr(rec, "expected_revision", None),
                                            evidence_ids=basis, diagnosed_at=rca.finished_at)
            return created, "created"
        except Exception as e:  # policy chặn (đã ghi audit) / incident đã đóng
            logger.warning("Agent không tạo được đề xuất cho %s: %s", incident_id, e)
            return None, "blocked"


# ---------------- recording (MVP-22) ----------------
def _recorder(ds: DataSource):
    """Bọc datasource để ghi lại khi `RECORDINGS_DIR` được đặt; không thì None (chạy như cũ)."""
    from src.config import get_settings

    if not get_settings().recordings_dir:
        return None
    from src.datasources.recording import RecordingDataSource

    return RecordingDataSource(ds)


def _save_recording(recorder, *, incident_id: str, window: TimeWindow, alerts: list[Alert], rca: RCAResult,
                    inc: Incident) -> None:
    """Ghi recording. Lỗi ghi không bao giờ làm hỏng kết quả chẩn đoán."""
    from src.config import get_settings
    from src.datasources.recording import save_recording

    try:
        path = save_recording(
            get_settings().recordings_dir, incident_id=incident_id, window=window, alerts=alerts,
            recorder=recorder, rca=rca,
            meta={"opened_at": inc.opened_at.isoformat(), "recorded_at": utcnow().isoformat()},
        )
        logger.info("Đã ghi recording %s (%d lời gọi)", path, len(recorder.calls))
    except Exception:
        logger.exception("Không ghi được recording cho %s", incident_id)


# ---------------- instance dùng chung ----------------
def default_datasource() -> DataSource | None:
    from src.config import get_settings

    return _live_datasource() if get_settings().datasource_mode == "live" else None


@lru_cache
def _live_datasource() -> DataSource:
    """Một instance cho cả tiến trình: dùng chung một `httpx.Client` (thread-safe), không rò kết nối mỗi lần chạy."""
    from src.datasources.live import LiveDataSource

    return LiveDataSource()


@lru_cache
def get_diagnosis_pipeline() -> DiagnosisPipeline:
    """Pipeline của tiến trình. Test thay bằng `app.dependency_overrides[get_diagnosis_pipeline]`."""
    from src.hitl.proposals import get_proposal_service
    from src.services.incident_service import get_incident_service

    return DiagnosisPipeline(get_incident_service(), get_proposal_service(), default_datasource)
