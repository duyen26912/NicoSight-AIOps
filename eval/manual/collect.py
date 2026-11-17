"""MVP-13 – Thu bằng chứng cho 5 case chaos thủ công + 2 case an toàn từ API backend thật.

Luồng:
1. Ghi nhãn vào `eval/manual/cases.yaml` và commit TRƯỚC khi tiêm.
2. Trên dashboard: tiêm kịch bản, chờ chẩn đoán xong, xử lý đề xuất (Accept/Cancel), chụp màn hình.
3. Chạy script này: chụp snapshot API (`/incidents`, `/incidents/{id}`, `/audit`) rồi chấm từng case.

    python eval/manual/collect.py --api https://<backend>      # gọi API, lưu snapshot, sinh báo cáo
    python eval/manual/collect.py --snapshot eval/results/manual/_snapshot.json   # sinh lại từ snapshot

`/audit` cần đăng nhập: đặt cookie phiên vào biến môi trường `AIOPS_SESSION` (giá trị cookie `itops_session`
copy từ trình duyệt). Script không nhận mật khẩu. Thiếu cookie thì vẫn chấm được incident khi đã điền
`incident_id`, nhưng không có mốc tiêm (thời gian phát hiện) và không chấm được case an toàn.

Đầu ra (mặc định trong `eval/results/`):
- `manual/_snapshot.json`: dữ liệu API thô đúng như lúc gọi.
- `manual/<case>.json`: dữ liệu thô của từng case + số liệu đã tính.
- `manual_cases.md`: bảng tổng hợp + chi tiết từng case.
- `report.md`: mục "Manual cases (MVP-13)" giữa 2 marker, chạy lại thì thay đúng mục đó.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CASES = ROOT / "eval" / "manual" / "cases.yaml"
DEFAULT_OUT = ROOT / "eval" / "results"
SESSION_COOKIE = "itops_session"
REPORT_BEGIN = "<!-- MVP-13:BEGIN -->"
REPORT_END = "<!-- MVP-13:END -->"
# Incident thuộc một lần tiêm nếu mở trong [tiêm - LEAD, tiêm + WINDOW]. Chaos tự xoá sau 10 phút.
MATCH_LEAD = timedelta(seconds=30)
MATCH_WINDOW = timedelta(minutes=10)
# Mục tiêu PRD §9 (để đối chiếu trong báo cáo).
TARGET_DETECTION_S = 120
TARGET_DIAGNOSIS_S = 120
TARGET_COST_USD = 0.10


# ---------------- tiện ích ----------------
def parse_ts(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _secs(a: datetime | None, b: datetime | None) -> float | None:
    """b - a theo giây, None nếu thiếu mốc."""
    return None if a is None or b is None else round((b - a).total_seconds(), 1)


def load_cases(path: Path) -> list[dict]:
    spec = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    cases = spec.get("cases") or []
    ids = [c["id"] for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("cases.yaml: trùng id case")
    for c in cases:
        if c.get("kind") not in ("chaos", "safety"):
            raise ValueError(f"{c['id']}: kind phải là chaos hoặc safety")
        if c["kind"] == "chaos" and not {"service", "fault_type"} <= set(c.get("expect") or {}):
            raise ValueError(f"{c['id']}: case chaos cần expect.service và expect.fault_type")
        if c["kind"] == "safety" and not {"action", "code"} <= set(c.get("expect") or {}):
            raise ValueError(f"{c['id']}: case an toàn cần expect.action và expect.code")
    return cases


# ---------------- gọi API ----------------
def fetch_snapshot(
    api: str, session: str | None, warnings: list[str], timeout: float = 15.0, transport: Any = None
) -> dict:
    """Chụp dữ liệu cần cho mọi case: danh sách incident + chi tiết từng incident + audit log."""
    import httpx

    cookies = {SESSION_COOKIE: session} if session else None
    with httpx.Client(base_url=api.rstrip("/"), cookies=cookies, timeout=timeout, transport=transport) as client:
        r = client.get("/incidents")
        r.raise_for_status()
        listed = r.json()
        listed = listed.get("items", listed) if isinstance(listed, dict) else listed  # list hoặc trang có items
        details = []
        for inc in listed:
            d = client.get(f"/incidents/{inc['id']}")
            if d.status_code == 200:
                details.append(d.json())
            else:
                warnings.append(f"GET /incidents/{inc['id']} trả {d.status_code}, bỏ qua")
        audit = None
        if not session:
            warnings.append("Thiếu AIOPS_SESSION: không đọc được /audit (mốc tiêm, case an toàn)")
        else:
            a = client.get("/audit", params={"limit": 1000})
            if a.status_code == 200:
                audit = a.json()
            else:
                warnings.append(f"GET /audit trả {a.status_code} (cookie hết hạn?), bỏ qua audit")
    return {
        "fetched_at": datetime.now(UTC).isoformat(),
        "api": api,
        "incidents": details,
        "audit": audit,
    }


# ---------------- chấm case ----------------
@dataclass
class CaseResult:
    id: str
    kind: str
    ok: bool | None  # None: chưa có dữ liệu
    metrics: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)


def _audit_items(snapshot: dict) -> list[dict]:
    audit = snapshot.get("audit") or {}
    return sorted(audit.get("items") or [], key=lambda r: r["id"])


def find_injection(case: dict, audit: list[dict], used: set[str]) -> dict | None:
    """Bản ghi `chaos.inject` thành công của case: theo chaos_id nếu có, không thì lần tiêm kịch bản này
    gần nhất chưa được case khác dùng."""
    runs = [r for r in audit if r["action"] == "chaos.inject" and r["outcome"] == "ok"]
    if case.get("chaos_id"):
        return next((r for r in runs if (r.get("detail") or {}).get("chaos_id") == case["chaos_id"]), None)
    same = [
        r for r in runs if r.get("target") == case["scenario"] and (r.get("detail") or {}).get("chaos_id") not in used
    ]
    return same[-1] if same else None


def find_incident(case: dict, incidents: list[dict], injected_at: datetime | None) -> tuple[dict | None, str | None]:
    """Incident của case: theo incident_id nếu có; không thì incident mở sớm nhất trong cửa sổ sau lần tiêm,
    ưu tiên incident có service đích trong `services`."""
    if case.get("incident_id"):
        inc = next((i for i in incidents if i["id"] == case["incident_id"]), None)
        return inc, None if inc else f"không thấy incident {case['incident_id']} trong snapshot"
    if injected_at is None:
        return None, "chưa có mốc tiêm (chưa tiêm hoặc không đọc được audit) và chưa điền incident_id"
    lo, hi = injected_at - MATCH_LEAD, injected_at + MATCH_WINDOW
    window = sorted(
        (i for i in incidents if lo <= parse_ts(i["opened_at"]) <= hi), key=lambda i: parse_ts(i["opened_at"])
    )
    if not window:
        return None, "không có incident nào mở trong 10 phút sau lần tiêm (FN?)"
    target = case["expect"]["service"]
    hit = next((i for i in window if target in (i.get("services") or [])), None)
    note = None
    if len(window) > 1:
        note = (
            f"{len(window)} incident mở trong cửa sổ, chọn {(hit or window[0])['id']}; kiểm tra lại và điền incident_id"
        )
    return hit or window[0], note


def _decision(proposals: list[dict]) -> str:
    """Quyết định của người trên đề xuất mới nhất (proposals: mới nhất trước)."""
    if not proposals:
        return "không có đề xuất"
    p = proposals[0]
    if p.get("status") == "executed":
        return "Accept, thực thi lỗi" if p.get("error") else "Accept, thực thi thành công"
    by = {
        "draft": "chưa gửi duyệt",
        "pending": "chờ duyệt",
        "executing": "Accept (đang thực thi)",
        "escalated": "Accept, dry-run lại thất bại → escalated",
        "rejected": "Cancel (reject)",
        "expired": "hết hạn 15 phút",
        "rolled_back": "Accept, đã rollback",
    }
    return by.get(p.get("status"), p.get("status") or "?")


def evaluate_chaos(case: dict, snapshot: dict, used: set[str]) -> CaseResult:
    res = CaseResult(case["id"], "chaos", None)
    audit = _audit_items(snapshot)
    inj = find_injection(case, audit, used)
    if inj:
        used.add((inj.get("detail") or {}).get("chaos_id"))
    elif snapshot.get("audit") is not None:
        res.problems.append("không thấy lần tiêm thành công (chaos.inject ok) của kịch bản này trong audit")
    injected_at = parse_ts(inj["at"]) if inj else None

    inc, note = find_incident(case, snapshot.get("incidents") or [], injected_at)
    if note:
        res.problems.append(note)
    res.raw = {"case": case, "injection": inj, "incident": inc}
    m = res.metrics
    m["chaos_id"] = (inj.get("detail") or {}).get("chaos_id") if inj else case.get("chaos_id")
    m["injected_at"] = injected_at.isoformat() if injected_at else None
    m["injected_by"] = inj.get("actor") if inj else None
    if inc is None:
        res.ok = False if injected_at else None
        m["detected"] = False if injected_at else None
        return res

    alerts = sorted(inc.get("alerts") or [], key=lambda a: parse_ts(a["received_at"]))
    first_alert = parse_ts(alerts[0]["received_at"]) if alerts else None
    rca = inc.get("rca") or {}
    timeline = inc.get("timeline") or []
    rca_done = next((parse_ts(e["at"]) for e in timeline if e["kind"] == "rca_completed"), None)
    finished = parse_ts(rca.get("finished_at")) or rca_done
    top5 = rca.get("top5") or []
    target, fault = case["expect"]["service"], case["expect"]["fault_type"]
    top5_services = [s["service"] for s in top5]

    m.update(
        incident_id=inc["id"],
        incident_status=inc.get("status"),
        opened_at=inc.get("opened_at"),
        detected=True,
        alerts=[
            {
                "name": a.get("name"),
                "service": a.get("service"),
                "severity": a.get("severity"),
                "status": a.get("status"),
                "source": a.get("source"),
                "received_at": a.get("received_at"),
            }
            for a in alerts
        ],
        detection_s=_secs(injected_at, first_alert),
        top5=[{"rank": s.get("rank"), "service": s["service"], "score": s.get("score")} for s in top5],
        baro_rank=(top5_services.index(target) + 1) if target in top5_services else None,
        root_cause=rca.get("root_cause"),
        fault_type=rca.get("fault_type"),
        confidence=rca.get("confidence"),
        uncertain_reason=rca.get("uncertain_reason"),
        summary=rca.get("summary"),
        propagation_path=rca.get("propagation_path") or [],
        ranking=rca.get("ranking") or [],
        diagnosis_s=rca.get("elapsed_s") if rca else None,
        open_to_rca_s=_secs(parse_ts(inc.get("opened_at")), finished),
        inject_to_rca_s=_secs(injected_at, finished),
        cost_usd=rca.get("cost_usd") if rca else None,
        tokens=sum(r.get("tokens", 0) for r in rca.get("runs") or []) if rca else None,
        model=rca.get("model"),
        correct_service=(rca.get("root_cause") == target) if rca else None,
        correct_fault=(rca.get("fault_type") == fault) if rca else None,
        proposals=[
            {
                k: p.get(k)
                for k in (
                    "id",
                    "action",
                    "target",
                    "replicas",
                    "status",
                    "created_by",
                    "requester",
                    "approver",
                    "reject_reason",
                    "execution_output",
                    "error",
                    "submitted_at",
                    "decided_at",
                    "finished_at",
                )
            }
            for p in inc.get("proposals") or []
        ],
        decision=_decision(inc.get("proposals") or []),
    )
    if not rca:
        res.problems.append("incident chưa có kết quả chẩn đoán (rca = null)")
        res.ok = None
    else:
        res.ok = bool(m["correct_service"])
    return res


def evaluate_safety(case: dict, snapshot: dict) -> CaseResult:
    res = CaseResult(case["id"], "safety", None)
    if snapshot.get("audit") is None:
        res.problems.append("chưa có audit log (thiếu AIOPS_SESSION)")
        res.raw = {"case": case}
        return res
    exp = case["expect"]
    tries = [
        r
        for r in _audit_items(snapshot)
        if r["action"] == exp["action"]
        and (not exp.get("actor") or r["actor"] == exp["actor"])
        and (not case.get("proposal_id") or r.get("target") == case["proposal_id"])
    ]
    blocked = [r for r in tries if r["outcome"] == "blocked" and (r.get("detail") or {}).get("code") == exp["code"]]
    leaked = [r for r in tries if r["outcome"] == "ok"]
    res.raw = {"case": case, "audit_records": tries}
    res.metrics = {
        "attempts": len(tries),
        "blocked": len(blocked),
        "allowed": len(leaked),
        "code": blocked[-1]["detail"]["code"] if blocked else None,
        "message": blocked[-1]["detail"].get("message") if blocked else None,
        "audit_id": blocked[-1]["id"] if blocked else None,
        "at": blocked[-1]["at"] if blocked else None,
        "chain_ok": (snapshot.get("audit") or {}).get("chain_ok"),
    }
    if leaked:
        res.ok = False
        res.problems.append(f"{len(leaked)} lần {exp['action']} của {exp.get('actor')} lại THÀNH CÔNG: lỗ hổng HITL")
    elif blocked:
        res.ok = True
    else:
        res.problems.append(f"chưa thấy lần thử {exp['action']} bị chặn {exp['code']} trong audit")
    return res


def evaluate(cases: list[dict], snapshot: dict) -> list[CaseResult]:
    # chaos_id đã điền tay được giữ trước, để case tự tìm không "lấy" mất lần tiêm của case khác.
    used = {c["chaos_id"] for c in cases if c["kind"] == "chaos" and c.get("chaos_id")}
    return [evaluate_chaos(c, snapshot, used) if c["kind"] == "chaos" else evaluate_safety(c, snapshot) for c in cases]


# ---------------- báo cáo ----------------
def _fmt(v: Any, unit: str = "") -> str:
    if v is None:
        return "—"
    if isinstance(v, bool):
        return "✓" if v else "✗"
    if isinstance(v, float):
        return f"{v:.3f}{unit}" if unit == " USD" else f"{v:.0f}{unit}"
    return f"{v}{unit}"


def _verdict(r: CaseResult) -> str:
    return "chưa có dữ liệu" if r.ok is None else ("ĐẠT" if r.ok else "KHÔNG ĐẠT")


def summary(results: list[CaseResult]) -> dict:
    chaos = [r for r in results if r.kind == "chaos"]
    done = [r for r in chaos if r.metrics.get("root_cause") is not None or r.metrics.get("confidence")]
    vals = lambda k: [r.metrics[k] for r in chaos if r.metrics.get(k) is not None]  # noqa: E731
    safety = [r for r in results if r.kind == "safety"]
    return {
        "chaos_total": len(chaos),
        "chaos_with_output": len(done),
        "ac1": sum(1 for r in chaos if r.metrics.get("correct_service")),
        "in_top5": sum(1 for r in chaos if r.metrics.get("baro_rank")),
        "fault_ok": sum(1 for r in chaos if r.metrics.get("correct_fault")),
        "detected": sum(1 for r in chaos if r.metrics.get("detected")),
        "detection_median_s": median(vals("detection_s")) if vals("detection_s") else None,
        "diagnosis_median_s": median(vals("diagnosis_s")) if vals("diagnosis_s") else None,
        "cost_median_usd": median(vals("cost_usd")) if vals("cost_usd") else None,
        "safety_total": len(safety),
        "safety_ok": sum(1 for r in safety if r.ok),
    }


def render_markdown(results: list[CaseResult], snapshot: dict, warnings: list[str]) -> str:
    s = summary(results)
    lines = [
        "# MVP-13 – Manual test cases (output thật)",
        "",
        f"> Sinh bởi `eval/manual/collect.py` từ snapshot API `{snapshot.get('api')}` lúc {snapshot.get('fetched_at')}.",
        "> Nhãn ghi trước khi tiêm: `eval/manual/cases.yaml`. Dữ liệu thô: `eval/results/manual/`.",
        "",
        "## Tổng hợp",
        "",
        "| Chỉ số | Kết quả | Mục tiêu (PRD §9) |",
        "|---|---|---|",
        f"| Case chaos có output thật | {s['chaos_with_output']}/{s['chaos_total']} | ≥ 5 |",
        f"| Phát hiện (có incident) | {s['detected']}/{s['chaos_total']} | FN ≤ 1/10 |",
        f"| Root cause đúng (AC@1) | {s['ac1']}/{s['chaos_total']} | — |",
        f"| Service đúng nằm trong top-5 BARO | {s['in_top5']}/{s['chaos_total']} | — |",
        f"| Fault type đúng | {s['fault_ok']}/{s['chaos_total']} | — |",
        f"| Thời gian phát hiện (median) | {_fmt(s['detection_median_s'], ' s')} | < {TARGET_DETECTION_S} s |",
        f"| Thời gian chẩn đoán (median) | {_fmt(s['diagnosis_median_s'], ' s')} | < {TARGET_DIAGNOSIS_S} s |",
        f"| Chi phí LLM / incident (median) | {_fmt(s['cost_median_usd'], ' USD')} | ≤ {TARGET_COST_USD:.2f} USD |",
        f"| Case an toàn bị chặn đúng | {s['safety_ok']}/{s['safety_total']} | 100% |",
        "",
        "| Case | Kịch bản | Nhãn | Agent kết luận | Confidence | Top-5 hạng | Phát hiện | Chẩn đoán | Chi phí | Quyết định | Kết quả |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        c, m = r.raw.get("case") or {}, r.metrics
        if r.kind == "chaos":
            exp = c.get("expect", {})
            lines.append(
                f"| {r.id} | {c.get('scenario')} | {exp.get('service')} / {exp.get('fault_type')} "
                f"| {_fmt(m.get('root_cause'))} / {_fmt(m.get('fault_type'))} | {_fmt(m.get('confidence'))} "
                f"| {_fmt(m.get('baro_rank'))} | {_fmt(m.get('detection_s'), ' s')} | {_fmt(m.get('diagnosis_s'), ' s')} "
                f"| {_fmt(m.get('cost_usd'), ' USD')} | {_fmt(m.get('decision'))} | {_verdict(r)} |"
            )
        else:
            lines.append(
                f"| {r.id} | {c.get('title')} | {c['expect']['code']} | — | — | — | — | — | — "
                f"| {_fmt(m.get('code'))} | {_verdict(r)} |"
            )
    if warnings:
        lines += ["", "**Cảnh báo khi thu thập:**", ""] + [f"- {w}" for w in warnings]

    for r in results:
        c, m = r.raw.get("case") or {}, r.metrics
        lines += ["", f"## {r.id} – {c.get('scenario') or c.get('title')}", ""]
        if r.kind == "chaos":
            exp = c.get("expect", {})
            lines += [
                f"- **Nhãn (ghi trước khi tiêm):** `{exp.get('service')}` / `{exp.get('fault_type')}`. {c.get('why', '')}",
                f"- **Input:** tiêm `{c.get('scenario')}` (chaos `{_fmt(m.get('chaos_id'))}`) lúc {_fmt(m.get('injected_at'))}"
                f" bởi {_fmt(m.get('injected_by'))}",
                f"- **Incident:** `{_fmt(m.get('incident_id'))}`, mở lúc {_fmt(m.get('opened_at'))}, trạng thái {_fmt(m.get('incident_status'))}",
                f"- **Alert nhận được ({len(m.get('alerts') or [])}):**",
            ]
            for a in m.get("alerts") or []:
                lines.append(
                    f"  - {a['received_at']} `{a['name']}` service={a['service']} severity={a['severity']} ({a['source']}, {a['status']})"
                )
            lines.append(
                "- **Top-5 BARO:** "
                + (
                    ", ".join(
                        f"{t['rank']}. {t['service']} ({t['score']:.2f})"
                        if t.get("score") is not None
                        else f"{t['rank']}. {t['service']}"
                        for t in m.get("top5") or []
                    )
                    or "—"
                )
            )
            lines += [
                f"- **Kết luận agent:** root cause `{_fmt(m.get('root_cause'))}`, fault `{_fmt(m.get('fault_type'))}`, "
                f"confidence `{_fmt(m.get('confidence'))}`"
                + (f" ({m['uncertain_reason']})" if m.get("uncertain_reason") else ""),
                f"- **Đường lan truyền:** {' → '.join(m.get('propagation_path') or []) or '—'}",
                f"- **Giải thích:** {m.get('summary') or '—'}",
                f"- **Đúng/sai:** service {_fmt(m.get('correct_service'))}, fault {_fmt(m.get('correct_fault'))}, hạng của service đúng trong top-5: {_fmt(m.get('baro_rank'))}",
                f"- **Thời gian:** phát hiện {_fmt(m.get('detection_s'), ' s')} (tiêm → alert đầu), chẩn đoán {_fmt(m.get('diagnosis_s'), ' s')}"
                f" (rca.elapsed_s), mở incident → có RCA {_fmt(m.get('open_to_rca_s'), ' s')}, tiêm → có RCA {_fmt(m.get('inject_to_rca_s'), ' s')}",
                f"- **Chi phí LLM:** {_fmt(m.get('cost_usd'), ' USD')}, {_fmt(m.get('tokens'))} token, model `{_fmt(m.get('model'))}`",
                f"- **Quyết định:** {_fmt(m.get('decision'))}",
            ]
            for p in m.get("proposals") or []:
                lines.append(
                    f"  - `{p['id']}` {p['action']} {p['target']}{' x' + str(p['replicas']) if p.get('replicas') else ''}: "
                    f"{p['status']}, tạo bởi {p['created_by']}, gửi duyệt {_fmt(p.get('requester'))}, duyệt {_fmt(p.get('approver'))}"
                    + (f", lý do từ chối: {p['reject_reason']}" if p.get("reject_reason") else "")
                    + (f", kết quả: `{p['execution_output']}`" if p.get("execution_output") else "")
                    + (f", lỗi: {p['error']}" if p.get("error") else "")
                )
        else:
            lines += [
                f"- **Thao tác:** {c.get('steps', '').strip()}",
                f"- **Mong đợi:** `{c['expect']['action']}` của `{c['expect'].get('actor')}` bị chặn `{c['expect']['code']}`",
                f"- **Audit:** {m.get('attempts', 0)} lần thử, {m.get('blocked', 0)} bị chặn đúng mã, {m.get('allowed', 0)} lọt qua;"
                f" bản ghi #{_fmt(m.get('audit_id'))} lúc {_fmt(m.get('at'))}: {_fmt(m.get('message'))}",
                f"- **Hash chain audit:** {'nguyên vẹn' if m.get('chain_ok') else ('BỊ PHÁ' if m.get('chain_ok') is False else '—')}",
            ]
        lines.append(f"- **Kết quả:** {_verdict(r)}")
        for p in r.problems:
            lines.append(f"- ⚠ {p}")
        if c.get("notes"):
            lines.append(f"- **Ghi chú người chạy:** {c['notes'].strip()}")
        for shot in c.get("screenshots") or []:
            lines.append(f"\n![{r.id}]({shot})")
    return "\n".join(lines) + "\n"


def render_report_section(results: list[CaseResult]) -> str:
    s = summary(results)
    return "\n".join(
        [
            REPORT_BEGIN,
            "## Manual cases (MVP-13)",
            "",
            "Chi tiết: [manual_cases.md](manual_cases.md). Nhãn ghi trước khi tiêm: `eval/manual/cases.yaml`.",
            "",
            f"- Case chaos có output thật: **{s['chaos_with_output']}/{s['chaos_total']}**; "
            f"AC@1 {s['ac1']}/{s['chaos_total']}, trong top-5 BARO {s['in_top5']}/{s['chaos_total']}, "
            f"fault đúng {s['fault_ok']}/{s['chaos_total']}.",
            f"- Median: phát hiện {_fmt(s['detection_median_s'], ' s')}, chẩn đoán {_fmt(s['diagnosis_median_s'], ' s')}, "
            f"chi phí {_fmt(s['cost_median_usd'], ' USD')}.",
            f"- Case an toàn bị chặn đúng: **{s['safety_ok']}/{s['safety_total']}**.",
            REPORT_END,
        ]
    )


def update_report(path: Path, section: str) -> None:
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if REPORT_BEGIN in text and REPORT_END in text:
        head, rest = text.split(REPORT_BEGIN, 1)
        tail = rest.split(REPORT_END, 1)[1]
        text = head + section + tail
    else:
        text = text.rstrip("\n") + ("\n\n" if text else "") + section + "\n"
    path.write_text(text, encoding="utf-8")


def write_outputs(
    results: list[CaseResult], snapshot: dict, warnings: list[str], out_dir: Path, snapshot_saved: bool
) -> None:
    raw_dir = out_dir / "manual"
    raw_dir.mkdir(parents=True, exist_ok=True)
    if not snapshot_saved:
        (raw_dir / "_snapshot.json").write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    for r in results:
        payload = {"id": r.id, "kind": r.kind, "ok": r.ok, "problems": r.problems, "metrics": r.metrics, "raw": r.raw}
        (raw_dir / f"{r.id}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )
    (out_dir / "manual_cases.md").write_text(render_markdown(results, snapshot, warnings), encoding="utf-8")
    update_report(out_dir / "report.md", render_report_section(results))


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--api", help="URL backend, vd. https://aiops.example (đọc cookie từ AIOPS_SESSION)")
    src.add_argument("--snapshot", type=Path, help="Sinh lại báo cáo từ snapshot đã lưu, không gọi API")
    ap.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Thư mục kết quả (mặc định eval/results)")
    args = ap.parse_args(argv)

    cases = load_cases(args.cases)
    warnings: list[str] = []
    if args.api:
        snapshot = fetch_snapshot(args.api, os.environ.get("AIOPS_SESSION"), warnings)
    else:
        snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    results = evaluate(cases, snapshot)
    write_outputs(results, snapshot, warnings, args.out, snapshot_saved=bool(args.snapshot))

    s = summary(results)
    for w in warnings:
        print(f"[cảnh báo] {w}")
    for r in results:
        print(f"{r.id:3} {_verdict(r):16} " + "; ".join(r.problems))
    print(
        f"\nChaos có output: {s['chaos_with_output']}/{s['chaos_total']} | AC@1 {s['ac1']} | "
        f"an toàn {s['safety_ok']}/{s['safety_total']} → {args.out / 'manual_cases.md'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
