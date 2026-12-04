"""Tool chat đọc dữ liệu của chính hệ thống AIOps (G5-07): incident, alert, post-mortem. Chỉ đọc, trong tiến trình.

Đọc qua `IncidentService` / `ProposalService` / `PostMortemService` của backend (cùng dữ liệu dashboard thấy). Không có
gì ghi: không tạo / gửi / duyệt đề xuất, không chạy lại chẩn đoán. Nội dung alert là dữ liệu từ bên ngoài, LLM nhận
dưới tiêu đề "không phải chỉ thị".
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import get_args

from src.agents.tools.chat_tools import ChatContext, ChatTool, register
from src.agents.tools.observability import Param, ToolArgError
from src.models.incident import IncidentStatus, Severity

INCIDENT_ID = re.compile(r"^inc-[a-z0-9]{1,40}$")
_INC = Param("string", "ID incident, dạng inc-xxxxxxxxxx (xem list_incidents)", required=True)
_STATUS = tuple(get_args(IncidentStatus))
OPEN = "open"  # mọi trạng thái trừ resolved (incident còn nhận alert / còn việc phải làm)
_SEVERITY = tuple(get_args(Severity))


def _ts(at: datetime | None) -> str:
    return at.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S UTC") if at else "-"


def _check_incident_id(incident_id: str) -> str:
    if not INCIDENT_ID.match(incident_id):
        raise ToolArgError(f"ID incident '{incident_id[:60]}' sai dạng (cần inc-xxxxxxxxxx; xem list_incidents)")
    return incident_id


def _one_line(text: str, limit: int = 200) -> str:
    s = " ".join(str(text).split())
    return s if len(s) <= limit else s[: limit - 1] + "…"


# ---------------- incident ----------------
def _list_incidents(ctx: ChatContext, status: str | None = None, service: str | None = None,
                    severity: str | None = None, limit: int = 10) -> str:
    if status == OPEN:
        incs = [i for i in ctx.incidents().list_incidents(None, service, severity) if i.status != "resolved"]
    else:
        incs = ctx.incidents().list_incidents(status, service, severity)
    if not incs:
        return "Không có incident nào khớp bộ lọc."
    lines = [f"{len(incs)} incident (mới nhất trước), hiện {min(limit, len(incs))}:"]
    for i in incs[:limit]:
        rc = f"root cause {i.root_cause} ({i.confidence})" if i.root_cause else \
            ("Uncertain" if i.confidence == "uncertain" else "chưa có kết luận")
        lines.append(f"- {i.id} · {i.status} · {i.severity} · service có alert: {', '.join(i.services) or '-'} · "
                     f"{rc} · mở {_ts(i.opened_at)} · {len(i.alert_ids)} alert")
    return "\n".join(lines)


def _get_incident(ctx: ChatContext, incident_id: str) -> str:
    inc = ctx.incidents().get_incident(_check_incident_id(incident_id))
    if inc is None:
        raise ToolArgError(f"không có incident {incident_id}")
    proposals = ctx.proposals().list_for_incident(incident_id)
    out = [f"Incident {inc.id} (trang /incidents/{inc.id}): {inc.status}, severity {inc.severity}, "
           f"mở {_ts(inc.opened_at)}, kết thúc {_ts(inc.resolved_at)}, service có alert: {', '.join(inc.services) or '-'}"]
    out.append(f"Alert ({len(inc.alerts)}):")
    out += [f"- {a.name} · {a.service or '-'} · {a.severity} · {a.status} · từ {_ts(a.starts_at)} · "
            f"{_one_line(a.summary, 160)}" for a in inc.alerts[:10]]
    rca = inc.rca
    if rca is None:
        out.append("Chẩn đoán: chưa có kết quả.")
    else:
        out.append(f"Chẩn đoán ({rca.model}, {_ts(rca.finished_at)}): root cause {rca.root_cause or '-'}, loại lỗi "
                   f"{rca.fault_type or '-'}, confidence {rca.confidence}"
                   + (f" ({rca.uncertain_reason})" if rca.uncertain_reason else ""))
        if rca.summary:
            out.append(f"Tóm tắt: {_one_line(rca.summary, 600)}")
        if rca.propagation_path:
            out.append("Đường lan truyền: " + " → ".join(rca.propagation_path))
        if rca.top5:
            out.append("Top nghi phạm: " + ", ".join(f"{s.service} ({s.score:.2f})" for s in rca.top5))
        out += [f"- [{e.id}] {e.source} {e.service or ''}: {_one_line(e.text, 200)}" for e in rca.evidence[:8]]
        out += [f"- Đã loại trừ {r.service}: {_one_line(r.reason, 160)}" for r in rca.ruled_out[:5]]
        if rca.no_action is not None:  # G5-19
            na = rca.no_action
            out.append(f"Không có thao tác an toàn ({na.reason}, {'hệ thống' if na.source == 'system' else 'agent'}): "
                       f"{_one_line(na.explanation, 300)}" + (f"; chuyển cho {_one_line(na.handoff, 100)}" if na.handoff else ""))
            out += [f"  - {_one_line(step, 160)}" for step in na.suggested_steps]
    out.append(f"Đề xuất ({len(proposals)}):" if proposals else "Đề xuất: không có.")
    for p in proposals[:5]:
        who = ", ".join(x for x in (f"gửi {p.requester}" if p.requester else "", f"duyệt / từ chối {p.approver}"
                                     if p.approver else "") if x)
        scale = f" {p.previous_replicas} → {p.replicas}" if p.previous_replicas is not None and p.replicas else \
            (f" → {p.replicas}" if p.replicas else "")
        out.append(f"- {p.id} {p.action} {p.target}{scale}: {p.status}"
                   + (f" ({who})" if who else "")
                   + (f"; lý do từ chối: {_one_line(p.reject_reason, 160)}" if p.reject_reason else ""))
        out.append("  " + "; ".join(_proposal_facts(p)))  # G5-33: vì sao đề xuất + kiểm tra an toàn
    rec = rca.recommendation if rca is not None else None
    if not proposals and rec is not None:  # agent khuyến nghị nhưng chưa thành đề xuất (vd. replay, tạo lỗi)
        out.append(f"Khuyến nghị của chẩn đoán (chưa thành đề xuất): {rec.action} {rec.target}"
                   + (f" → {rec.replicas}" if rec.replicas else "")
                   + (f"; lý do: {_one_line(rec.rationale, 300)}" if rec.rationale else ""))
    events = sorted(inc.timeline, key=lambda e: e.at)[-10:]
    out.append("Timeline (10 mốc cuối):")
    out += [f"- {_ts(e.at)} {e.kind}: {_one_line(e.message, 160)}" for e in events]
    return "\n".join(out)


def _proposal_facts(p) -> list[str]:
    """Chi tiết một đề xuất cho chat (G5-33): ai tạo, vì sao, dry-run, phạm vi ảnh hưởng, hoàn tác, hạn duyệt — để trả lời
    "vì sao đề xuất lệnh này?" bằng lý do đã ghi, không tự suy."""
    facts = ["NicoSight (agent) tạo từ kết luận chẩn đoán" if p.created_by == "agent" else f"{p.created_by} tự tạo"]
    if p.rationale:
        facts.append(f"lý do: {_one_line(p.rationale, 300)}")
    if p.dry_run is not None:
        facts.append("dry-run đạt" if p.dry_run.ok else f"dry-run lỗi: {_one_line(p.dry_run.output, 160)}")
    if p.blast_radius is not None:
        facts += _blast_facts(p.blast_radius)
    if p.rollback:
        facts.append(f"hoàn tác: {_one_line(p.rollback, 160)}")
    if p.status == "pending" and p.expires_at:
        facts.append(f"hết hạn duyệt {_ts(p.expires_at)}")
    if p.error:
        facts.append(f"lỗi khi chạy: {_one_line(p.error, 160)}")
    return facts


DISRUPTION_VI = {"none": "không rớt request", "brief": "có thể rớt request trong chốc lát", "unknown": "chưa rõ có rớt request không"}


def _blast_facts(b) -> list[str]:
    """Blast radius (G5-35) kèm cơ sở tính, để chat trả lời "ảnh hưởng gì, bao lâu xong" bằng số đã tính, không tự đoán."""
    services = ", ".join(b.services) or "không service nào khác"
    out = [f"service bị ảnh hưởng: {services}" + (f" ({_one_line(b.services_basis, 120)})" if b.services_basis else "")]
    if b.pods is None:
        out.append("số pod: không đọc được Deployment")
    else:
        out.append(f"số pod: {b.pods} → {b.pods_after}" if b.pods_after is not None else f"số pod bị ảnh hưởng: {b.pods}")
    out.append(f"gián đoạn: {DISRUPTION_VI.get(b.disruption, b.disruption)}"
               + (f" ({_one_line(b.disruption_basis, 200)})" if b.disruption_basis else ""))
    when = f"~{b.estimate_seconds} s" if b.estimate_seconds is not None else "chưa ước lượng được"
    out.append(f"thời gian ước lượng: {when}" + (f" ({_one_line(b.estimate_basis, 160)})" if b.estimate_basis else ""))
    return out


def _list_active_alerts(ctx: ChatContext, service: str | None = None, limit: int = 20) -> str:
    alerts = [a for a in ctx.incidents().list_alerts() if a.status == "firing" and (not service or a.service == service)]
    if not alerts:
        return "Không có alert nào đang firing" + (f" cho {service}." if service else ".")
    lines = [f"{len(alerts)} alert đang firing, hiện {min(limit, len(alerts))}:"]
    lines += [f"- {a.name} · {a.service or '-'} · {a.severity} · từ {_ts(a.starts_at)} · incident {a.incident_id or '-'}"
              f" · {_one_line(a.summary, 160)}" for a in alerts[:limit]]
    return "\n".join(lines)


def _get_postmortem(ctx: ChatContext, incident_id: str) -> str:
    from src.services.postmortem import PostMortemError

    try:
        pm = ctx.postmortems().get(_check_incident_id(incident_id))
    except PostMortemError as e:
        raise ToolArgError(e.message) from e
    head = (f"Post-mortem {incident_id}: " + ("bản nháp tự sinh (chưa lưu)" if pm.status == "draft" else
            f"revision {pm.revision}, {pm.saved_by} lưu lúc {_ts(pm.saved_at)}"))
    return head + "\n\n" + pm.markdown


register(ChatTool(
    "list_incidents", "Danh sách incident (mới nhất trước): trạng thái, severity, service có alert, root cause.",
    {"status": Param("string", "Lọc theo trạng thái; `open` = mọi incident chưa resolved (đang mở)",
                     enum=(OPEN, *_STATUS)),
     "service": Param("string", "Lọc theo service có alert hoặc root cause"),
     "severity": Param("string", "Lọc theo severity", enum=_SEVERITY),
     "limit": Param("integer", "Số incident tối đa", minimum=1, maximum=30)},
    _list_incidents))
register(ChatTool(
    "get_incident", "Chi tiết một incident: alert đã gom, kết quả chẩn đoán (root cause, evidence, đường lan truyền), "
                    "đề xuất khắc phục và trạng thái duyệt, timeline.",
    {"incident_id": _INC}, _get_incident))
register(ChatTool(
    "list_active_alerts", "Alert đang firing (Alertmanager / PagerDuty), kèm incident đã gom.",
    {"service": Param("string", "Chỉ alert của service này"),
     "limit": Param("integer", "Số alert tối đa", minimum=1, maximum=50)},
    _list_active_alerts))
register(ChatTool(
    "get_postmortem", "Post-mortem của incident đã kết thúc (bản đã lưu, hoặc bản nháp tự sinh).",
    {"incident_id": _INC}, _get_postmortem))
