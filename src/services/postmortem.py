"""Post-mortem tự sinh + lưu bản SRE đã sửa (G5-03, PRD F8). API ở `src/api/postmortem.py`, model ở `models/postmortem.py`.

- Bản nháp sinh **bằng code** (template, không LLM) từ dữ liệu đã có: timeline của incident, kết quả RCA, các đề xuất
  và audit log của incident (`models.audit.concerns_incident`). Không bịa: thiếu dữ liệu thì ghi rõ là không có.
- Chữ lấy từ nguồn ngoài (summary / tên alert, lý do reject, output lệnh) đi qua `_md` (escape Markdown, một dòng) hoặc
  `_code` (code span), để alert không chèn được link, ảnh hay HTML vào bài.
- Lưu: mỗi lần SRE lưu là một revision mới (chỉ thêm). Chỉ SRE; mọi kết quả của `save` có audit `postmortem.save`
  (kể cả bị chặn), lỗi bị chặn mang `audited = True` để route không ghi lần nữa.
- Có DB: bảng `postmortems` (migration 006, chỉ INSERT / SELECT). Lưu revision và audit trong CÙNG transaction, dưới
  advisory lock `POSTMORTEM_LOCK` nên hai SRE lưu cùng lúc không ra trùng revision (người sau nhận 409).
- Không cấu hình DB: giữ revision trong bộ nhớ tiến trình (mất khi restart).
- Memory live (G5-29.1, PRD v2.27): revision lưu kèm khối `memory` (SRE xác nhận service / loại lỗi / hiệu quả xử lý,
  chọn dùng làm kinh nghiệm). Bản nháp gợi ý khối này từ RCA (`suggest_memory`). Đánh dấu dùng làm kinh nghiệm một
  post-mortem nhắc case RCAEval ngoài Train / `inject_time` → 422 `KNOWLEDGE_LEAK` (cùng luật kho RAG, G4-09; DB có
  CHECK tương ứng, migration 010). Agent đọc ở `KnowledgeStore.postmortems`.
- Review sau sự cố (G6-9, PRD v2.37): Team Lead đóng / trả lại / mở lại (`review`), mỗi lần là một dòng chỉ thêm
  (bảng `postmortem_reviews`, migration 012), cùng advisory lock với `save`. `review_status` không lưu: tính lúc đọc
  bằng `derive_review_status` (hàm thuần) từ trạng thái incident + revision mới nhất + lần review cuối. Vai trò kiểm
  ở đây (không chỉ ở route); mọi kết quả có audit `postmortem.review`. Đóng rồi thì `save` bị chặn
  (409 `POSTMORTEM_CLOSED`). Lưu / review ghi mốc timeline (`postmortem_saved`, `review_*`) và phát `incident.updated`.
- Không phải incident nào cũng cần post-mortem (PRD v2.39): `postmortem_requirement` (hàm thuần trên incident) quyết
  định mặc định `pending` hay `not_required`; Team Lead `waive` (đóng không cần post-mortem) / `require` (yêu cầu
  viết) khi chưa có revision, lưu như một dòng review có `revision` NULL (migration 014).
"""

from __future__ import annotations

import hashlib
import re
import threading
from collections.abc import Callable, Iterable
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta

from psycopg.types.json import Jsonb

from src.models.audit import ACTION_INCIDENT_VIEW, AuditRecord, concerns_incident
from src.models.incident import Incident, IncidentDetail, sev_label
from src.models.postmortem import (
    ENDED_STATUSES,
    PostMortem,
    PostMortemMemory,
    PostMortemReview,
    PostMortemSections,
    PostMortemUpdate,
    ReviewRequest,
    ReviewStatus,
    render_markdown,
)
from src.models.proposal import Proposal
from src.services.knowledge_guard import text_leaks

POSTMORTEM_LOCK = 31303  # cạnh STATE_LOCK / AUDIT_LOCK của services/db.py
ACTION_SAVE = "postmortem.save"
ACTION_REVIEW = "postmortem.review"
NONE = "_Không có._"

STATUS_VI = {
    "resolved": "Đã xử lý (mọi alert đã hết)",
    "failed": "Thất bại (thực thi lỗi, đã chuyển cho người xử lý)",
    "rejected": "Đề xuất bị từ chối",
    "expired": "Đề xuất quá hạn duyệt (15 phút)",
}
PROPOSAL_STATUS_VI = {
    "draft": "nháp, chưa gửi duyệt",
    "pending": "đang chờ duyệt",
    "executing": "đang thực thi",
    "executed": "đã thực thi",
    "rejected": "bị từ chối",
    "expired": "quá hạn duyệt",
    "rolled_back": "đã rollback",
    "escalated": "đã chuyển cho người xử lý",
}
CONFIDENCE_VI = {"high": "cao", "medium": "trung bình", "uncertain": "không chắc chắn (Uncertain)"}


class PostMortemError(Exception):
    """Lỗi nghiệp vụ, route đổi thành `ApiError`. `audited`: đã ghi audit (route không ghi lần nữa)."""

    def __init__(self, status: int, code: str, message: str, *, audited: bool = False):
        super().__init__(message)
        self.status, self.code, self.message, self.audited = status, code, message, audited


# ---------------- định dạng an toàn ----------------
_MD_SPECIAL = re.compile(r"([\\`*_{}\[\]()<>#+!|~])")


def _md(text: object, limit: int = 500) -> str:
    """Chữ tự do từ nguồn ngoài → 1 dòng Markdown đã escape (không thành link / ảnh / HTML / tiêu đề)."""
    s = " ".join(str(text).split())
    if len(s) > limit:
        s = s[: limit - 1] + "…"
    return _MD_SPECIAL.sub(r"\\\1", s)


def _code(text: object, limit: int = 200) -> str:
    """Định danh (service, action, id) → code span; bỏ backtick nên không thoát ra khỏi span được."""
    s = " ".join(str(text).replace("`", "'").split())[:limit]
    return f"`{s}`" if s else "`-`"


def _ts(at: datetime | None) -> str:
    return at.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S UTC") if at else "?"


def _duration(start: datetime, end: datetime | None) -> str:
    if end is None:
        return "?"
    secs = max(0, int((end - start).total_seconds()))
    h, rem = divmod(secs, 3600)
    m, s = divmod(rem, 60)
    return f"{h} giờ {m} phút {s} giây" if h else f"{m} phút {s} giây"


# ---------------- sinh bản nháp ----------------
def build_sections(inc: IncidentDetail, audit: Iterable[AuditRecord]) -> PostMortemSections:
    """Bản nháp 4 phần từ incident (kèm `rca`, `proposals`) và audit của nó. Hàm thuần, không I/O."""
    proposal_ids = {p.id for p in inc.proposals}
    records = sorted(
        (r for r in audit if concerns_incident(r, inc.id, proposal_ids) and r.action != ACTION_INCIDENT_VIEW),
        key=lambda r: r.id,
    )
    return PostMortemSections(
        timeline=_timeline(inc),
        root_cause=_root_cause(inc),
        remediation=_remediation(inc, records),
        outcome=_outcome(inc),
    )


def _timeline(inc: IncidentDetail) -> str:
    events = sorted(inc.timeline, key=lambda e: e.at)
    if not events:
        return NONE
    return "\n".join(f"- **{_ts(e.at)}** · {_code(e.kind)} · {_md(e.message)}" for e in events)


CHANGE_RELATION_VI = {
    "root_cause": "liên quan (trên service gốc)",
    "propagation_path": "liên quan (trên đường lan truyền)",
    "suspect": "trên nghi phạm, không phải gốc",
    "not_involved": "đã loại (service không bất thường / không liên quan)",
    "remediation": "hành động khắc phục (HITL), không phải nguyên nhân",
}


def _root_cause(inc: IncidentDetail) -> str:
    rca = inc.rca
    if rca is None:
        return "_Không có kết quả chẩn đoán cho incident này._"
    lines: list[str] = []
    if rca.root_cause and rca.confidence != "uncertain":
        lines.append(f"- **Service gốc:** {_code(rca.root_cause)}")
        lines.append(f"- **Loại lỗi:** {_code(rca.fault_type or 'không rõ')}")
    else:
        reason = f" ({_code(rca.uncertain_reason)})" if rca.uncertain_reason else ""
        lines.append(f"- **Service gốc:** chưa xác định, agent trả Uncertain{reason} và giao SRE")
        if rca.top5:
            lines.append("- **Nghi vấn hàng đầu:** " + ", ".join(_code(s.service) for s in rca.top5))
    lines.append(f"- **Độ tin cậy:** {CONFIDENCE_VI.get(rca.confidence, rca.confidence)}")
    if rca.propagation_path:
        lines.append("- **Đường lan truyền:** " + " → ".join(_code(s) for s in rca.propagation_path))
    lines.append(f"- **Chẩn đoán:** {_ts(rca.started_at)} → {_ts(rca.finished_at)}, model {_code(rca.model)}, "
                 f"chi phí ${rca.cost_usd:.3f}")
    out = "\n".join(lines)
    if rca.summary:
        out += f"\n\n{_md(rca.summary, 2000)}"
    if rca.evidence:
        out += "\n\n**Bằng chứng:**\n\n" + "\n".join(
            f"- {_code(e.id)} ({e.source}, {_code(e.service or '-')}): {_md(e.text)}" for e in rca.evidence
        )
    if rca.ruled_out:
        out += "\n\n**Đã loại trừ:**\n\n" + "\n".join(f"- {_code(r.service)}: {_md(r.reason)}" for r in rca.ruled_out)
    if rca.changes:  # G5-26.2: thay đổi trong cửa sổ và quan hệ với kết luận (code phân loại)
        out += "\n\n**Thay đổi trong cửa sổ:**\n\n" + "\n".join(
            f"- {_code(c.evidence_id)} {CHANGE_RELATION_VI[c.relation]}: {_md(c.text)}" for c in rca.changes
        )
    return out


def _proposal_line(p: Proposal) -> str:
    what = f"{_code(p.action)} {_code(p.target)}"
    if p.action == "scale":
        what += f" → {p.replicas} replica (trước đó {p.previous_replicas if p.previous_replicas is not None else '?'})"
    if p.pod:
        what += f" pod {_code(p.pod)}"
    parts = [f"- {_code(p.id)} {what}: **{PROPOSAL_STATUS_VI.get(p.status, p.status)}**"]
    who = [f"tạo bởi {_code(p.created_by)}"]
    if p.requester:
        who.append(f"gửi duyệt {_code(p.requester)} lúc {_ts(p.submitted_at)}")
    if p.approver:
        verb = "từ chối" if p.status == "rejected" else "duyệt"
        who.append(f"{verb} {_code(p.approver)} lúc {_ts(p.decided_at)}")
    parts.append("  - " + ", ".join(who))
    if p.dry_run is not None:
        parts.append(f"  - Dry-run: {'đạt' if p.dry_run.ok else 'không đạt'}")
    if p.recheck is not None:
        parts.append(f"  - Kiểm tra lại trước khi chạy: policy {p.recheck.policy}, dry-run {p.recheck.dry_run}")
    if p.reject_reason:
        parts.append(f"  - Lý do từ chối: {_md(p.reject_reason)}")
    if p.execution_output:
        parts.append(f"  - Kết quả thực thi ({_ts(p.finished_at)}): {_md(p.execution_output, 300)}")
    if p.error:
        parts.append(f"  - Lỗi: {_md(p.error, 300)}")
    if p.rollback:
        parts.append(f"  - Rollback: {_md(p.rollback)}")
    return "\n".join(parts)


def _remediation(inc: IncidentDetail, records: list[AuditRecord]) -> str:
    proposals = sorted(inc.proposals, key=lambda p: p.created_at)
    out = "\n".join(_proposal_line(p) for p in proposals) if proposals else (
        "_Không có thao tác khắc phục nào được đề xuất hoặc thực hiện._"
    )
    if inc.rca and inc.rca.recommendation and not proposals:
        rec = inc.rca.recommendation
        out += f"\n\nAgent khuyến nghị {_code(rec.action)} {_code(rec.target)} nhưng chưa có đề xuất nào được tạo."
    na = inc.rca.no_action if inc.rca else None
    if na is not None:  # G5-19: kết luận chắc nhưng không có thao tác an toàn trong allowlist
        who = "hệ thống" if na.source == "system" else "agent"
        out += f"\n\n**Không có thao tác an toàn** ({_code(na.reason)}, {who}): {_md(na.explanation)}"
        out += "".join(f"\n- {_md(step, 200)}" for step in na.suggested_steps)
        if na.handoff:
            out += f"\n\nChuyển cho: {_md(na.handoff, 100)}"
    if records:
        out += "\n\n**Nhật ký thao tác (audit):**\n\n" + "\n".join(
            f"- **{_ts(r.at)}** · {_code(r.actor)} · {_code(r.action)} · {_code(r.target or '-')} · {r.outcome}"
            + (f" ({_code(r.detail['code'])})" if r.outcome != "ok" and r.detail.get("code") else "")
            for r in records
        )
    return out


def _outcome(inc: IncidentDetail) -> str:
    end = inc.resolved_at
    if end is None and inc.timeline:
        end = max(e.at for e in inc.timeline)
    lines = [
        f"- **Trạng thái cuối:** {STATUS_VI.get(inc.status, inc.status)}",
        f"- **Mức độ:** {_code(inc.severity)}",
        f"- **Mở lúc:** {_ts(inc.opened_at)}",
        f"- **Kết thúc lúc:** {_ts(end)}" + ("" if inc.resolved_at else " (sự kiện cuối cùng)"),
        f"- **Thời gian xử lý:** {_duration(inc.opened_at, end)}",
        f"- **Alert đã gom:** {len(inc.alert_ids)}",
        "- **Service có alert:** " + (", ".join(_code(s) for s in inc.services) or "không có"),
    ]
    return "\n".join(lines)


# ---------------- gợi ý memory cho bản nháp (G5-29.1) ----------------
def suggest_memory(inc: IncidentDetail) -> PostMortemMemory:
    """Gợi ý từ RCA + kết quả đề xuất; SRE xác nhận / sửa trước khi lưu. Không có root cause (Uncertain) → không dùng."""
    rca = inc.rca
    service = rca.root_cause if rca and rca.root_cause and rca.confidence != "uncertain" else None
    statuses = {p.status for p in inc.proposals or []}
    if inc.status == "failed" or statuses & {"rolled_back", "escalated"}:
        effect = "not_effective"
    elif inc.status == "resolved" and "executed" in statuses:
        effect = "effective"
    else:
        effect = "unknown"
    try:
        return PostMortemMemory(use=service is not None, service=service,
                                fault_type=rca.fault_type if service else None, remediation=effect)
    except ValueError:  # tên service ngoài dạng tên Deployment: để SRE tự điền
        return PostMortemMemory(use=False, remediation=effect)


def memory_leaks(sections: PostMortemSections, memory: PostMortemMemory | None) -> list[str]:
    """Lý do không được dùng làm kinh nghiệm (rỗng = được): cùng luật kho RAG (G4-09, migration 003 / 010)."""
    if memory is None or not memory.use:
        return []
    blob = "\n".join([*sections.model_dump().values(), memory.model_dump_json()])
    return text_leaks(blob)


# ---------------- review sau sự cố (G6-9) ----------------
# Trạng thái review phải có để làm từng thao tác. `waive` / `require` chỉ khi chưa có revision (pending / not_required).
REVIEW_FROM: dict[str, ReviewStatus] = {"close": "in_review", "return": "in_review", "reopen": "closed",
                                        "waive": "pending", "require": "not_required"}
REVIEW_TIMELINE_KIND = {"close": "review_closed", "return": "review_returned", "reopen": "review_reopened",
                        "waive": "review_waived", "require": "review_required"}
REVIEW_VERB_VI = {"close": "đóng", "return": "trả lại", "reopen": "mở lại", "waive": "đóng không cần post-mortem",
                  "require": "yêu cầu post-mortem"}
REVIEW_STATUS_VI: dict[str, str] = {
    "not_ended": "incident chưa kết thúc",
    "pending": "chờ SRE viết post-mortem",
    "not_required": "không cần post-mortem",
    "in_review": "chờ Team Lead review",
    "changes_requested": "đã trả lại, chờ SRE sửa",
    "closed": "đã đóng",
}


# PRD v2.39: incident cần post-mortem khi một trong các điều kiện dưới đây đúng; còn lại mặc định `not_required`.
POSTMORTEM_SEVERITIES = frozenset({"critical", "error"})  # SEV0, SEV1
POSTMORTEM_MIN_DURATION = timedelta(minutes=15)


def postmortem_requirement(inc: Incident) -> str | None:
    """Hàm thuần: lý do incident (đã kết thúc) cần post-mortem, None = không bắt buộc. Có người ra quyết định thay đổi
    hệ thống (HITL) hoặc kết thúc không êm thì luôn cần; incident tự hết chỉ cần khi nặng (SEV0 / SEV1) VÀ kéo dài,
    vì alert nặng tự hết sau vài phút (đa số incident thật) không có gì để rút kinh nghiệm."""
    if inc.status in ENDED_STATUSES - {"resolved"}:
        return f"Incident kết thúc ở trạng thái {inc.status} ({STATUS_VI[inc.status]})"
    if any(e.kind == "proposal_submitted" for e in inc.timeline):
        return "Có đề xuất khắc phục đã gửi Team Lead duyệt (HITL)"
    if inc.severity in POSTMORTEM_SEVERITIES and inc.resolved_at is not None:
        duration = inc.resolved_at - inc.opened_at
        if duration >= POSTMORTEM_MIN_DURATION:
            minutes = int(duration.total_seconds() // 60)
            return f"{sev_label(inc.severity)} kéo dài {minutes} phút (≥ {POSTMORTEM_MIN_DURATION.seconds // 60} phút)"
    return None


def derive_review_status(incident_status: str, latest_revision: int, last_action: str | None = None,
                         last_action_revision: int | None = None, *, required: bool = True) -> ReviewStatus:
    """Hàm thuần: `review_status` từ trạng thái incident, revision mới nhất (0 = chưa lưu), lần review cuối
    (`action`, `revision` lúc review; None = chưa review) và luật có bắt buộc post-mortem không (`required`)."""
    if incident_status not in ENDED_STATUSES:
        return "not_ended"
    if latest_revision <= 0:
        if last_action == "waive":
            return "not_required"
        if last_action == "require":
            return "pending"
        return "pending" if required else "not_required"
    if last_action == "close":
        return "closed"
    if last_action == "return" and latest_revision <= (last_action_revision or 0):
        return "changes_requested"
    return "in_review"  # chưa review, review cuối là mở lại, hoặc trả lại nhưng SRE đã lưu revision mới hơn


def _status_of(inc: Incident, latest_revision: int, reviews: list[PostMortemReview]) -> ReviewStatus:
    last = reviews[-1] if reviews else None
    return derive_review_status(inc.status, latest_revision, last.action if last else None,
                                last.revision if last else None, required=postmortem_requirement(inc) is not None)


# ---------------- lưu ----------------
class MemoryStore:
    """Revision + review trong bộ nhớ khi không có DB (một bản cho cả tiến trình)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.revisions: dict[str, list[PostMortem]] = {}
        self.reviews: dict[str, list[PostMortemReview]] = {}


_PROCESS_MEMORY = MemoryStore()


class PostMortemService:
    """`incidents`: `IncidentService`-like (`get_incident`), `proposals`: (`list_for_incident`), `audit`: `AuditLog`.

    `database`: `src.services.db.Database` (None = bộ nhớ).
    """

    def __init__(self, incidents, proposals, audit, database=None, *, memory: MemoryStore | None = None,
                 clock: Callable[[], datetime] = lambda: datetime.now(UTC)):
        self.incidents, self.proposals, self.audit, self.database = incidents, proposals, audit, database
        self.memory = memory or MemoryStore()
        self._clock = clock

    # ---- đọc ----
    def _incident(self, incident_id: str) -> IncidentDetail:
        inc = self.incidents.get_incident(incident_id)
        if inc is None:
            raise PostMortemError(404, "NOT_FOUND", "incident không tồn tại")
        inc.proposals = self.proposals.list_for_incident(incident_id)
        if inc.proposals:  # đề xuất hết hạn tính lười có thể vừa đổi trạng thái incident
            inc.status = self.incidents.get_incident(incident_id).status
        return inc

    def _ended_incident(self, incident_id: str) -> IncidentDetail:
        inc = self._incident(incident_id)
        if inc.status not in ENDED_STATUSES:
            raise PostMortemError(409, "INCIDENT_NOT_ENDED",
                                  f"Incident đang ở trạng thái {inc.status}, chỉ có post-mortem khi đã kết thúc")
        return inc

    def draft(self, inc: IncidentDetail) -> PostMortem:
        sections = build_sections(inc, self.audit.records())
        return PostMortem(incident_id=inc.id, status="draft", revision=0, sections=sections,
                          markdown=render_markdown(inc.id, sections), generated_at=self._clock(),
                          memory=suggest_memory(inc))

    def get(self, incident_id: str) -> PostMortem:
        inc = self._ended_incident(incident_id)
        if self.database is None:
            with self.memory.lock:
                latest, reviews = self._latest(None, incident_id), self._reviews(None, incident_id)
        else:
            with self.database.transaction() as conn:
                latest, reviews = self._latest(conn, incident_id), self._reviews(conn, incident_id)
        pm = latest or self.draft(inc)
        pm.review_status = _status_of(inc, latest.revision if latest else 0, reviews)
        pm.reviews, pm.required_reason = reviews, postmortem_requirement(inc)
        return pm

    def review_statuses(self, incidents: Iterable[Incident]) -> dict[str, ReviewStatus]:
        """`review_status` của nhiều incident (G6-9, `GET /incidents`): MỘT truy vấn gộp cho các incident đã kết
        thúc (revision mới nhất + review cuối); incident chưa kết thúc không cần đọc gì."""
        incs = list(incidents)
        ended = [i.id for i in incs if i.status in ENDED_STATUSES]
        facts: dict[str, tuple[int, str | None, int | None]] = {}
        if ended and self.database is None:
            with self.memory.lock:
                for iid in ended:
                    revs, reviews = self.memory.revisions.get(iid), self.memory.reviews.get(iid)
                    last = reviews[-1] if reviews else None
                    facts[iid] = (revs[-1].revision if revs else 0, last.action if last else None,
                                  last.revision if last else None)
        elif ended:
            with self.database.transaction() as conn:
                rows = conn.execute(
                    "SELECT i.id, COALESCE((SELECT max(p.revision) FROM postmortems p WHERE p.incident_id = i.id), 0), "
                    "r.action, r.revision FROM unnest(%s::text[]) AS i(id) "
                    "LEFT JOIN LATERAL (SELECT action, revision FROM postmortem_reviews pr "
                    "WHERE pr.incident_id = i.id ORDER BY seq DESC LIMIT 1) r ON true",
                    (ended,),
                ).fetchall()
            facts = {r[0]: (r[1], r[2], r[3]) for r in rows}
        return {i.id: derive_review_status(i.status, *facts.get(i.id, (0, None, None)),
                                           required=postmortem_requirement(i) is not None) for i in incs}

    def saved(self, incident_id: str) -> PostMortem | None:
        """Revision SRE đã lưu gần nhất, None nếu chưa lưu. Không dựng bản nháp (không đọc audit): cho chat tra nhiều
        incident một lượt (G5-34 `find_similar_incidents`)."""
        if self.database is None:
            with self.memory.lock:
                return self._latest(None, incident_id)
        with self.database.transaction() as conn:
            return self._latest(conn, incident_id)

    # ---- lưu ----
    def _write_tx(self):
        """(transaction DB dưới POSTMORTEM_LOCK, khóa bộ nhớ): `save` và `review` dùng chung."""
        if self.database is not None:
            return self.database.transaction(POSTMORTEM_LOCK), nullcontext()
        return nullcontext(), self.memory.lock

    def save(self, incident_id: str, body: PostMortemUpdate, actor: str, role: str | None) -> PostMortem:
        """Chỉ SRE. Lỗi: 403 ROLE_FORBIDDEN, 404, 409 INCIDENT_NOT_ENDED / POSTMORTEM_CLOSED / POSTMORTEM_CONFLICT,
        422 KNOWLEDGE_LEAK. Mọi kết quả có audit."""
        tx, mem = self._write_tx()
        with tx as conn, mem:
            try:
                if role != "sre":
                    raise PostMortemError(403, "ROLE_FORBIDDEN", "Chỉ SRE được sửa và lưu post-mortem")
                inc = self._ended_incident(incident_id)
                latest = self._latest(conn, incident_id)
                current = latest.revision if latest else 0
                reviews = self._reviews(conn, incident_id)
                if _status_of(inc, current, reviews) == "closed":
                    raise PostMortemError(409, "POSTMORTEM_CLOSED",
                                          "Post-mortem đã được Team Lead đóng review; muốn sửa thì Team Lead mở lại")
                if body.base_revision != current:
                    raise PostMortemError(409, "POSTMORTEM_CONFLICT",
                                          f"Post-mortem đã được lưu ở revision {current} "
                                          f"(đang sửa từ {body.base_revision}); tải lại rồi sửa tiếp")
                leaks = memory_leaks(body.sections, body.memory)
                if leaks:
                    raise PostMortemError(422, "KNOWLEDGE_LEAK",
                                          "Không dùng làm kinh nghiệm cho agent được: " + "; ".join(leaks[:3])
                                          + ". Bỏ chọn 'dùng làm kinh nghiệm' hoặc sửa nội dung")
                now = self._clock()
                pm = PostMortem(
                    incident_id=incident_id, status="saved", revision=current + 1, sections=body.sections,
                    markdown=render_markdown(incident_id, body.sections),
                    generated_at=latest.generated_at if latest else now, saved_by=actor, saved_at=now,
                    memory=body.memory,
                )
                self._append(conn, pm)
            except PostMortemError as e:
                self.audit.append(actor, ACTION_SAVE, incident_id, "blocked",
                                  {"code": e.code, "message": e.message, "incident_id": incident_id}, role=role)
                e.audited = True
                raise
            self.audit.append(actor, ACTION_SAVE, incident_id, "ok", {
                "incident_id": incident_id,
                "revision": pm.revision,
                "sha256": hashlib.sha256(pm.markdown.encode()).hexdigest(),
                "memory": pm.memory.model_dump() if pm.memory else None,
            }, role=role)
            self.incidents.add_timeline(incident_id, "postmortem_saved",
                                        f"{actor} lưu post-mortem revision {pm.revision}")
        pm.review_status = _status_of(inc, pm.revision, reviews)
        pm.reviews, pm.required_reason = reviews, postmortem_requirement(inc)
        return pm

    # ---- review sau sự cố (G6-9) ----
    def review(self, incident_id: str, req: ReviewRequest, actor: str, role: str | None) -> PostMortem:
        """Chỉ Team Lead: đóng / trả lại / mở lại; v2.39: `waive` (đóng không cần post-mortem) / `require` (yêu cầu viết)
        khi chưa có revision. Lỗi: 403 ROLE_FORBIDDEN, 404, 409 INCIDENT_NOT_ENDED / POSTMORTEM_NOT_SAVED (đóng khi
        chưa có revision) / INVALID_REVIEW_TRANSITION / REVIEW_CONFLICT (`revision` khác revision mới nhất). Mọi kết
        quả có audit `postmortem.review`. v2.39 bỏ 409 INCIDENT_NOT_RESOLVED: incident failed / rejected / expired luôn
        cần post-mortem nên phải đóng được."""
        tx, mem = self._write_tx()
        with tx as conn, mem:
            try:
                if role != "lead":
                    raise PostMortemError(403, "ROLE_FORBIDDEN", "Chỉ Team Lead được review post-mortem")
                inc = self._ended_incident(incident_id)
                latest = self._latest(conn, incident_id)
                current = latest.revision if latest else 0
                reviews = self._reviews(conn, incident_id)
                status = _status_of(inc, current, reviews)
                verb = REVIEW_VERB_VI[req.action]
                if req.action == "close" and latest is None:
                    raise PostMortemError(409, "POSTMORTEM_NOT_SAVED",
                                          "Chưa có post-mortem nào được SRE lưu, chưa đóng review được")
                if status != REVIEW_FROM[req.action]:
                    raise PostMortemError(409, "INVALID_REVIEW_TRANSITION",
                                          f"Không {verb} được khi review đang ở {status} ({REVIEW_STATUS_VI[status]})")
                if req.revision != current:
                    raise PostMortemError(409, "REVIEW_CONFLICT",
                                          f"Post-mortem đã có revision {current} (đang xem {req.revision}); "
                                          "tải lại rồi review")
                rv = PostMortemReview(seq=len(reviews) + 1, action=req.action,
                                      revision=current if current > 0 else None, reason=req.reason,
                                      actor=actor, at=self._clock())
                self._append_review(conn, incident_id, rv)
            except PostMortemError as e:
                self.audit.append(actor, ACTION_REVIEW, incident_id, "blocked",
                                  {"code": e.code, "message": e.message, "incident_id": incident_id,
                                   "action": req.action}, role=role)
                e.audited = True
                raise
            reviews.append(rv)
            new_status = _status_of(inc, current, reviews)
            self.audit.append(actor, ACTION_REVIEW, incident_id, "ok", {
                "incident_id": incident_id,
                "action": rv.action,
                "seq": rv.seq,
                "revision": rv.revision,
                "reason": rv.reason,
                "review_status": new_status,
            }, role=role)
            message = (f"{actor} {verb} review post-mortem (revision {rv.revision})" if rv.revision
                       else f"{actor} {verb}")
            if rv.reason:
                message += f": {' '.join(rv.reason.split())[:200]}"
            self.incidents.add_timeline(incident_id, REVIEW_TIMELINE_KIND[rv.action], message)
        pm = latest or self.draft(inc)  # waive / require: chưa có revision, trả bản nháp như GET
        pm.review_status, pm.reviews, pm.required_reason = new_status, reviews, postmortem_requirement(inc)
        return pm

    # ---- kho: conn None = bộ nhớ (người gọi giữ memory.lock) ----
    def _latest(self, conn, incident_id: str) -> PostMortem | None:
        if conn is None:
            revs = self.memory.revisions.get(incident_id)
            return revs[-1].model_copy(deep=True) if revs else None
        row = conn.execute(
            "SELECT revision, sections, generated_at, saved_by, saved_at, memory FROM postmortems "
            "WHERE incident_id = %s ORDER BY revision DESC LIMIT 1",
            (incident_id,),
        ).fetchone()
        if row is None:
            return None
        sections = PostMortemSections.model_validate(row[1])
        return PostMortem(incident_id=incident_id, status="saved", revision=row[0], sections=sections,
                          markdown=render_markdown(incident_id, sections), generated_at=row[2], saved_by=row[3],
                          saved_at=row[4], memory=PostMortemMemory.model_validate(row[5]) if row[5] else None)

    def _reviews(self, conn, incident_id: str) -> list[PostMortemReview]:
        if conn is None:
            return [r.model_copy() for r in self.memory.reviews.get(incident_id, [])]
        rows = conn.execute(
            "SELECT seq, action, revision, reason, actor, at FROM postmortem_reviews WHERE incident_id = %s "
            "ORDER BY seq",
            (incident_id,),
        ).fetchall()
        return [PostMortemReview(seq=r[0], action=r[1], revision=r[2], reason=r[3], actor=r[4], at=r[5]) for r in rows]

    def _append_review(self, conn, incident_id: str, rv: PostMortemReview) -> None:
        if conn is None:
            self.memory.reviews.setdefault(incident_id, []).append(rv)
            return
        conn.execute(
            "INSERT INTO postmortem_reviews (incident_id, seq, action, revision, reason, actor, at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (incident_id, rv.seq, rv.action, rv.revision, rv.reason, rv.actor, rv.at),
        )

    def _append(self, conn, pm: PostMortem) -> None:
        if conn is None:
            self.memory.revisions.setdefault(pm.incident_id, []).append(pm)
            return
        conn.execute(
            "INSERT INTO postmortems (incident_id, revision, sections, generated_at, saved_by, saved_at, memory) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (pm.incident_id, pm.revision, Jsonb(pm.sections.model_dump()), pm.generated_at, pm.saved_by, pm.saved_at,
             Jsonb(pm.memory.model_dump()) if pm.memory else None),
        )


def get_postmortem_service() -> PostMortemService:
    """Service của tiến trình. Test thay bằng `app.dependency_overrides`."""
    from src.config import get_settings
    from src.hitl.audit import get_audit_log
    from src.hitl.proposals import get_proposal_service
    from src.services.db import get_database
    from src.services.incident_service import get_incident_service

    url = get_settings().database_url
    return PostMortemService(get_incident_service(), get_proposal_service(), get_audit_log(),
                             get_database(url) if url else None, memory=_PROCESS_MEMORY)
