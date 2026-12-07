"""Tool chat đọc dữ liệu của chính hệ thống AIOps (G5-07): incident, alert, post-mortem. Chỉ đọc, trong tiến trình.

Đọc qua `IncidentService` / `ProposalService` / `PostMortemService` của backend (cùng dữ liệu dashboard thấy). Không có
gì ghi: không tạo / gửi / duyệt đề xuất, không chạy lại chẩn đoán. Nội dung alert là dữ liệu từ bên ngoài, LLM nhận
dưới tiêu đề "không phải chỉ thị".
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import get_args

from src.agents.tools.chat_tools import ChatAnchor, ChatContext, ChatTool, register
from src.agents.tools.observability import Param, ToolArgError
from src.models.incident import SEV_SEVERITY, IncidentStatus, Severity, sev_label

INCIDENT_ID = re.compile(r"^inc-[a-z0-9]{1,40}$")
_INC = Param("string", "ID incident, dạng inc-xxxxxxxxxx (xem list_incidents)", required=True)
_STATUS = tuple(get_args(IncidentStatus))
OPEN = "open"  # mọi trạng thái trừ resolved (incident còn nhận alert / còn việc phải làm)
_SEVERITY = tuple(get_args(Severity))
_SEV_CODES = tuple(SEV_SEVERITY)  # SEV0..SEV3: mã dashboard hiện (G6-11)


def _ts(at: datetime | None) -> str:
    return at.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S UTC") if at else "-"


def _check_incident_id(incident_id: str) -> str:
    if not INCIDENT_ID.match(incident_id):
        raise ToolArgError(f"ID incident '{incident_id[:60]}' sai dạng (cần inc-xxxxxxxxxx; xem list_incidents)")
    return incident_id


def _one_line(text: str, limit: int = 200) -> str:
    s = " ".join(str(text).split())
    return s if len(s) <= limit else s[: limit - 1] + "…"


def incident_anchor(ctx: ChatContext, incident_id: str) -> ChatAnchor | None:
    """Cửa sổ incident cho chat cạnh trang incident (G6-17 H): đúng `window_of` của `/context` (alert sớm nhất − 30'
    → bây giờ, tối đa alert + 90', dừng 5' sau resolved). Không có incident → None."""
    from src.services.incident_context import window_of

    inc = ctx.incidents().get_incident(_check_incident_id(incident_id))
    if inc is None:
        return None
    alert_time, w = window_of(inc, ctx.clock())
    return ChatAnchor(inc.id, alert_time, w.start, w.end)


# ---------------- incident ----------------
def _list_incidents(ctx: ChatContext, status: str | None = None, service: str | None = None,
                    severity: str | None = None, limit: int = 10) -> str:
    severity = SEV_SEVERITY.get(severity or "", severity)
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
        lines.append(f"- {i.id} · {i.status} · {sev_label(i.severity)} · service có alert: {', '.join(i.services) or '-'} · "
                     f"{rc} · mở {_ts(i.opened_at)} · {len(i.alert_ids)} alert")
    return "\n".join(lines)


def _get_incident(ctx: ChatContext, incident_id: str) -> str:
    inc = ctx.incidents().get_incident(_check_incident_id(incident_id))
    if inc is None:
        raise ToolArgError(f"không có incident {incident_id}")
    proposals = ctx.proposals().list_for_incident(incident_id)
    out = [f"Incident {inc.id} (trang /incidents/{inc.id}): {inc.status}, mức {sev_label(inc.severity)}, "
           f"mở {_ts(inc.opened_at)}, kết thúc {_ts(inc.resolved_at)}, service có alert: {', '.join(inc.services) or '-'}"]
    # G5-34: ai đang xử lý (IC, G5-21)
    out.append(f"Incident Commander: {inc.commander} (nhận từ {_ts(inc.commander_since)})" if inc.commander
               else "Incident Commander: chưa có người nhận")
    out.append(f"Alert ({len(inc.alerts)}):")
    out += [f"- {a.name} · {a.service or '-'} · {sev_label(a.severity)} · {a.status} · từ {_ts(a.starts_at)} · "
            f"{_one_line(a.summary, 160)}" for a in inc.alerts[:10]]
    rca = inc.rca
    if rca is None:
        out.append("Chẩn đoán: chưa có kết quả.")
    else:
        out.append(f"Chẩn đoán ({rca.model}, {_ts(rca.finished_at)}): root cause {rca.root_cause or '-'}, loại lỗi "
                   f"{rca.fault_type or '-'}, confidence {rca.confidence}"
                   + (f" ({rca.uncertain_reason})" if rca.uncertain_reason else "")
                   + f"; mất {rca.elapsed_s:.0f} s, chi phí LLM ${rca.cost_usd:.4f}")  # G5-34
        if rca.summary:
            out.append(f"Tóm tắt: {_one_line(rca.summary, 600)}")
        if rca.propagation_path:
            out.append("Đường lan truyền: " + " → ".join(rca.propagation_path))
        if rca.top5:
            out.append("Top nghi phạm: " + ", ".join(f"{s.service} ({s.score:.2f})" for s in rca.top5))
        out += _evidence_lines(rca)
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


# G6-17 H: tóm tắt incident (cả khối ngữ cảnh của prompt chat) không cắt im lặng 8 evidence đầu nữa: evidence agent
# trích trong kết luận đứng trước, phần còn lại điền tới `MAX_EVIDENCE`; cắt thì nói còn bao nhiêu và ID nào.
MAX_EVIDENCE = 10
MAX_CITED = 15  # kết luận trích nhiều hơn MAX_EVIDENCE thì vẫn hiện đủ phần trích (tới trần này)
MAX_LISTED_IDS = 40
MAX_EVIDENCE_QUERY = 10
_EVIDENCE_REF = re.compile(r"\b([mltgc]-\d+)\b")


def cited_evidence_ids(rca) -> list[str]:
    """ID evidence kết luận dựa vào, theo thứ tự: Verifier giữ (grounded) → agent trích (runs[0]) → nhắc trong tóm tắt."""
    out: list[str] = []
    verification = getattr(rca, "verification", None)
    runs = getattr(rca, "runs", None) or []
    for ids in (getattr(verification, "grounded_ids", None) or [], runs[0].evidence_ids if runs else [],
                _EVIDENCE_REF.findall(rca.summary or "")):
        out += [i for i in ids if i not in out]
    return out


def _evidence_line(e, cited: bool) -> str:
    return (f"- [{e.id}]{' (kết luận trích)' if cited else ''} {e.source} {e.service or ''}: "
            f"{_one_line(e.text, 200)}")


def _evidence_lines(rca) -> list[str]:
    if not rca.evidence:
        return []
    cited = set(cited_evidence_ids(rca))
    ordered = [e for e in rca.evidence if e.id in cited] + [e for e in rca.evidence if e.id not in cited]
    n = max(MAX_EVIDENCE, min(MAX_CITED, sum(1 for e in ordered if e.id in cited)))
    shown, rest = ordered[:n], ordered[n:]
    lines = [f"Bằng chứng ({len(rca.evidence)}, phần kết luận trích đứng trước):"]
    lines += [_evidence_line(e, e.id in cited) for e in shown]
    if rest:
        ids = ", ".join(e.id for e in rest[:MAX_LISTED_IDS]) + (", …" if len(rest) > MAX_LISTED_IDS else "")
        lines.append(f"(còn {len(rest)} bằng chứng, hỏi theo id bằng get_evidence: {ids})")
    return lines


def _get_evidence(ctx: ChatContext, incident_id: str, ids: str) -> str:
    inc = ctx.incidents().get_incident(_check_incident_id(incident_id))
    if inc is None:
        raise ToolArgError(f"không có incident {incident_id}")
    if inc.rca is None:
        return f"Incident {incident_id} chưa có kết quả chẩn đoán, nên chưa có bằng chứng."
    wanted = list(dict.fromkeys(_EVIDENCE_REF.findall(ids)))
    if not wanted:
        raise ToolArgError("không đọc được ID evidence nào (dạng m-1, l-2, t-3, g-4, c-5; cách nhau bằng dấu phẩy)")
    if len(wanted) > MAX_EVIDENCE_QUERY:
        raise ToolArgError(f"tối đa {MAX_EVIDENCE_QUERY} ID mỗi lần, nhận {len(wanted)}")
    by_id = {e.id: e for e in inc.rca.evidence}
    cited = set(cited_evidence_ids(inc.rca))
    out = []
    for i in wanted:
        e = by_id.get(i)
        if e is None:
            out.append(f"- [{i}]: không có trong bằng chứng của incident này (có thể Verifier đã bỏ, hoặc ID sai)")
            continue
        ref = _one_line(json.dumps(e.ref, ensure_ascii=False, default=str), 300) if e.ref else "-"
        out.append(f"- [{e.id}]{' (kết luận trích)' if e.id in cited else ''} {e.source} {e.service or '-'}, lúc "
                   f"{_ts(e.observed_at)}: {_one_line(e.text, 500)}\n  nguồn gốc: {ref}")
    return f"Bằng chứng của incident {incident_id}:\n" + "\n".join(out)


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
    lines += [f"- {a.name} · {a.service or '-'} · {sev_label(a.severity)} · từ {_ts(a.starts_at)} · incident {a.incident_id or '-'}"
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


# ---------------- quá trình chẩn đoán (G5-34) ----------------
STAGE_VI = {
    "evidence": "Evidence layer (topology, xếp hạng nghi phạm, thu bằng chứng)",
    "rag": "Tra tri thức (RAG, memory live)",
    "investigate": "Điều tra (vòng ReAct: LLM + tool + checklist)",
    "verify": "Verifier (grounding)",
    "propose": "Tạo đề xuất",
}


def _secs(ms: int | None) -> str:
    return f"{ms / 1000:.1f} s" if ms is not None else "-"


def _span_ms(steps) -> int | None:
    """Thời gian thực của một chặng: từ bước bắt đầu sớm nhất tới bước xong muộn nhất (bước lồng nhau không cộng dồn)."""
    ends = [s.ended_at for s in steps if s.ended_at]
    if not ends:
        return None
    return max(0, round((max(ends) - min(s.started_at for s in steps)).total_seconds() * 1000))


def _get_diagnosis_trace(ctx: ChatContext, incident_id: str, generation: int | None = None) -> str:
    """Tóm tắt sổ bước G5-30 (cùng nguồn `GET /incidents/{id}/trace`). Chỉ số đếm, tên bước / tool, thời gian, chi phí
    và trạng thái checklist do code tính; KHÔNG đưa input / output thô của LLM hay tool (có thể chứa nội dung alert)."""
    from src.services import agent_trace

    inc = ctx.incidents().get_incident(_check_incident_id(incident_id))
    if inc is None:
        raise ToolArgError(f"không có incident {incident_id}")
    trace_url = inc.rca.trace_url if inc.rca is not None else None
    tr = agent_trace.get_trace(incident_id, generation, trace_url=trace_url, ledger=ctx.step_ledger())
    if generation is not None and tr.generations and generation not in tr.generations:
        raise ToolArgError(f"incident {incident_id} không có lần chẩn đoán {generation}; có: "
                           + ", ".join(map(str, tr.generations)))
    if tr.status == "empty":
        return (f"Incident {incident_id}: không có sổ bước chẩn đoán (chưa chẩn đoán, hoặc chẩn đoán trước khi có sổ "
                f"bước G5-30)." + (f" Trace Langfuse: {trace_url}" if trace_url else ""))
    steps = tr.steps
    head = f"Quá trình chẩn đoán incident {incident_id}, lần {tr.generation}"
    if len(tr.generations) > 1:
        head += f" (có {len(tr.generations)} lần: {', '.join(map(str, tr.generations))}; xem lần khác bằng generation)"
    out = [head + (": ĐANG CHẠY (số liệu chưa đủ)" if tr.status == "running" else ": đã xong")]
    models = sorted({s.model for s in steps if s.kind == "generation" and s.model})
    out.append(f"Bắt đầu {_ts(tr.started_at)}, kết thúc {_ts(tr.finished_at)}, tổng {_secs(tr.duration_ms)}; "
               f"{tr.llm_calls} lời gọi LLM" + (f" ({', '.join(models)})" if models else "")
               + f", {tr.tool_calls} lời gọi tool, {tr.tokens} token, chi phí ${tr.cost_usd:.4f}")
    if tr.trace_url:
        out.append(f"Trace Langfuse: {tr.trace_url}")

    out.append("Theo chặng:")
    for stage, label in STAGE_VI.items():
        group = [s for s in steps if s.stage == stage]
        if not group:
            continue
        line = f"- {label}: {len(group)} bước, {_secs(_span_ms(group))}"
        if stage == "investigate":
            rounds = sum(1 for s in group if s.name.startswith("iteration-"))
            attempts = sorted({s.name for s in steps if s.name.startswith("attempt-")})
            line += f"; {rounds} vòng ReAct" + (f" qua {len(attempts)} lần chạy (self-consistency)" if attempts else "")
        elif stage == "propose":
            line += "; " + ", ".join(f"{s.status}" + (f" ({_one_line(s.status_message, 120)})" if s.status_message
                                                        else "") for s in group)
        out.append(line)

    tools: dict[str, list[int]] = {}  # tên → [số lần, số lần lỗi]
    for s in steps:
        if s.name.startswith("tool:"):
            n = tools.setdefault(s.name[5:], [0, 0])
            n[0] += 1
            n[1] += s.status in ("warning", "error")
    if tools:
        out.append("Tool đã gọi: " + ", ".join(
            f"{name} ×{n}" + (f" ({bad} lỗi)" if bad else "")
            for name, (n, bad) in sorted(tools.items(), key=lambda kv: (-kv[1][0], kv[0]))))

    checks = [s for s in steps if s.name == "checklist" and isinstance(s.output, dict)]
    if checks:
        c, items = checks[-1].output, checks[-1].output.get("items") or {}
        verdict = "đạt" if not c.get("missing") else ("chưa đạt, vẫn nhận kết luận" + (
            f" ({_one_line(c['forced'], 80)})" if c.get("forced") else " (hết lượt / dừng sớm)") if c.get("accepted") else "chưa đạt")
        out.append(f"Checklist (xét {len(checks)} lần, kết quả lần cuối): {verdict}; nguồn bằng chứng: "
                   f"{', '.join(map(str, items.get('sources') or [])) or 'không có'}; path khớp topology: "
                   f"{'có' if items.get('path_valid') else 'không'}; nghi phạm top-5: "
                   f"{', '.join(map(str, items.get('suspects') or [])) or '-'}; chưa xét: "
                   f"{', '.join(map(str, items.get('unconsidered') or [])) or 'không'}")

    bad = [s for s in steps if s.status in ("warning", "error") and not s.name.startswith("tool:")]
    if bad:
        out.append("Bước có cảnh báo / lỗi:")
        out += [f"- {s.name} ({s.status})" + (f": {_one_line(s.status_message, 160)}" if s.status_message else "")
                for s in bad[:5]]
    rca = inc.rca
    if rca is not None and tr.generation == tr.generations[-1]:
        out.append(f"Kết luận lần này: root cause {rca.root_cause or '-'} ({rca.confidence}); đã loại trừ: "
                   + (", ".join(r.service for r in rca.ruled_out) or "không có") + " (lý do: xem get_incident)")
    return "\n".join(out)


# ---------------- incident tương tự (G5-34) ----------------
SIMILAR_MAX_CANDIDATES = 50  # incident đã kết thúc gần nhất được xét (mỗi ứng viên khớp đọc chi tiết + post-mortem)


def _confirmed(ctx: ChatContext, incident_id: str):
    """Post-mortem ĐÃ LƯU (bản nháp không tính: chưa có ai xác nhận) hoặc None."""
    return ctx.postmortems().saved(incident_id)


def _find_similar_incidents(ctx: ChatContext, incident_id: str, limit: int = 5) -> str:
    """Incident live ĐÃ KẾT THÚC giống incident này: cùng root cause (agent kết luận hoặc SRE xác nhận ở post-mortem),
    cùng loại lỗi, chung service có alert. Lọc theo trường, không tìm ngữ nghĩa. Nguồn là `IncidentService` (chỉ incident
    live của hệ thống, không có case RCAEval Dev / Test)."""
    from src.models.postmortem import ENDED_STATUSES, REMEDIATION_VI

    svc = ctx.incidents()
    me = svc.get_incident(_check_incident_id(incident_id))
    if me is None:
        raise ToolArgError(f"không có incident {incident_id}")
    my_rc = me.rca.root_cause if me.rca is not None else me.root_cause
    my_ft = me.rca.fault_type if me.rca is not None else None
    mine = set(me.services)
    if not my_rc and not mine:
        return f"Incident {incident_id} chưa có root cause hay service có alert để so."
    ended = [i for i in svc.list_incidents() if i.id != incident_id and i.status in ENDED_STATUSES]
    ended = ended[:SIMILAR_MAX_CANDIDATES]

    scored = []
    for cand in ended:
        theirs = set(cand.services)
        if not (mine & theirs or (my_rc and (cand.root_cause == my_rc or my_rc in theirs))
                or (cand.root_cause and cand.root_cause in mine)):
            continue  # không chung service nào: bỏ, khỏi đọc chi tiết
        detail = svc.get_incident(cand.id)
        if detail is None:
            continue
        pm = _confirmed(ctx, cand.id)
        mem = pm.memory if pm is not None and pm.memory is not None and pm.memory.use else None
        rc = detail.rca.root_cause if detail.rca is not None else detail.root_cause
        ft = detail.rca.fault_type if detail.rca is not None else None
        why, score = [], 0.0
        if my_rc and my_rc in (rc, mem.service if mem else None):
            why.append(f"cùng root cause {my_rc}" + (" (SRE xác nhận)" if mem and mem.service == my_rc else ""))
            score += 3
        elif my_rc and my_rc in theirs:
            why.append(f"{my_rc} (root cause incident này) cũng có alert ở đó")
            score += 1
        elif rc and rc in mine:
            why.append(f"root cause của incident đó ({rc}) có alert ở incident này")
            score += 1
        if my_ft and my_ft in (ft, mem.fault_type if mem else None):
            why.append(f"cùng loại lỗi {my_ft}")
            score += 2
        common = mine & theirs
        if common:
            why.append("chung service có alert: " + ", ".join(sorted(common)))
            score += len(common) / len(mine | theirs)
        scored.append((score, cand.opened_at, detail, rc, ft, pm, mem, why))
    if not scored:
        return (f"Không có incident đã kết thúc nào tương tự {incident_id} (đã xét {len(ended)} incident gần nhất; so "
                f"root cause, loại lỗi, service có alert).")
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)

    out = [f"{len(scored)} incident đã kết thúc tương tự {incident_id} (root cause {my_rc or '-'}, loại lỗi "
           f"{my_ft or '-'}, service có alert {', '.join(me.services) or '-'}), hiện {min(limit, len(scored))}, giống "
           f"nhất trước. Chỉ incident live của hệ thống này, so theo trường (không phải tìm ngữ nghĩa):"]
    for _score, _at, d, rc, ft, pm, mem, why in scored[:limit]:
        conf = d.rca.confidence if d.rca is not None else d.confidence
        out.append(f"- {d.id} ({d.status}, mở {_ts(d.opened_at)}, trang /incidents/{d.id}): {'; '.join(why)}. "
                   f"Agent kết luận: {rc or 'không có root cause'}" + (f" / {ft}" if ft else "")
                   + (f" ({conf})" if conf else ""))
        props = ctx.proposals().list_for_incident(d.id)
        if props:
            out.append("  Đề xuất: " + "; ".join(
                f"{p.action} {p.target}" + (f" → {p.replicas}" if p.replicas else "") + f": {p.status}"
                + (f" (duyệt / từ chối: {p.approver})" if p.approver else "")
                + (f", lý do từ chối: {_one_line(p.reject_reason, 140)}" if p.reject_reason else "")
                + (f", lỗi: {_one_line(p.error, 100)}" if p.error else "") for p in props[:3]))
        else:
            out.append("  Đề xuất: không có.")
        if pm is None:
            out.append("  Post-mortem: chưa có bản SRE lưu.")
        elif mem is None:
            out.append(f"  Post-mortem: {pm.saved_by} lưu (revision {pm.revision}), không đánh dấu dùng làm kinh nghiệm.")
        else:
            out.append(f"  Post-mortem: {pm.saved_by} lưu (revision {pm.revision}), xác nhận root cause {mem.service}"
                       + (f" / {mem.fault_type}" if mem.fault_type else "")
                       + f", cách xử lý {REMEDIATION_VI.get(mem.remediation, mem.remediation)}. Đọc đủ: get_postmortem.")
    return "\n".join(out)


register(ChatTool(
    "list_incidents", "Danh sách incident (mới nhất trước): trạng thái, mức (SEV0–SEV3), service có alert, root cause.",
    {"status": Param("string", "Lọc theo trạng thái; `open` = mọi incident chưa resolved (đang mở)",
                     enum=(OPEN, *_STATUS)),
     "service": Param("string", "Lọc theo service có alert hoặc root cause"),
     "severity": Param("string", "Lọc theo mức: mã SEV0–SEV3 hoặc giá trị API", enum=(*_SEV_CODES, *_SEVERITY)),
     "limit": Param("integer", "Số incident tối đa", minimum=1, maximum=30)},
    _list_incidents))
register(ChatTool(
    "get_incident", "Chi tiết một incident: alert đã gom, kết quả chẩn đoán (root cause, evidence, đường lan truyền), "
                    "đề xuất khắc phục và trạng thái duyệt, timeline.",
    {"incident_id": _INC}, _get_incident))
register(ChatTool(
    "get_evidence", "Nội dung đầy đủ của một số bằng chứng (evidence) của incident theo ID: nguồn, service, thời điểm, "
                    "mô tả, nguồn gốc (tool / query). Dùng cho ID mà get_incident / ngữ cảnh incident chỉ liệt kê tên.",
    {"incident_id": _INC,
     "ids": Param("string", f"ID evidence cách nhau bằng dấu phẩy, vd. m-3, l-2 (tối đa {MAX_EVIDENCE_QUERY})",
                  required=True)},
    _get_evidence))
register(ChatTool(
    "list_active_alerts", "Alert đang firing (Alertmanager / PagerDuty), kèm incident đã gom.",
    {"service": Param("string", "Chỉ alert của service này"),
     "limit": Param("integer", "Số alert tối đa", minimum=1, maximum=50)},
    _list_active_alerts))
register(ChatTool(
    "get_postmortem", "Post-mortem của incident đã kết thúc (bản đã lưu, hoặc bản nháp tự sinh).",
    {"incident_id": _INC}, _get_postmortem))
register(ChatTool(
    "get_diagnosis_trace", "NicoSight đã chẩn đoán incident thế nào: các chặng (evidence layer → RAG → vòng ReAct → "
                           "checklist → Verifier → đề xuất), tool đã gọi bao nhiêu lần, checklist, thời gian, token, "
                           "chi phí, link Langfuse.",
    {"incident_id": _INC,
     "generation": Param("integer", "Lần chẩn đoán (bỏ trống = lần mới nhất)", minimum=1, maximum=100)},
    _get_diagnosis_trace))
register(ChatTool(
    "find_similar_incidents", "Incident live đã kết thúc giống incident này (cùng root cause / loại lỗi / service có "
                              "alert) kèm kết cục: đề xuất đã chạy hay bị từ chối (lý do), hiệu quả theo post-mortem.",
    {"incident_id": _INC, "limit": Param("integer", "Số incident tối đa", minimum=1, maximum=10)},
    _find_similar_incidents))
