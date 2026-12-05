"""MVP-13 – Thu bằng chứng cho 5 case chaos thủ công + 2 case an toàn từ API backend thật.

Luồng:
1. Ghi nhãn vào `eval/manual/cases.yaml` và commit TRƯỚC khi tiêm.
2. Trên dashboard: tiêm kịch bản, chờ chẩn đoán xong, xử lý đề xuất (Accept/Cancel), chụp màn hình.
3. Chạy script này: chụp snapshot API (`/incidents`, `/incidents/{id}`, `/audit`) rồi chấm từng case.

    python eval/manual/collect.py --api https://<backend>      # gọi API, lưu snapshot, sinh báo cáo
    python eval/manual/collect.py --snapshot eval/results/manual/_snapshot.json   # sinh lại từ snapshot

`--api` là gốc backend; script tự thêm `/api/v1` nếu thiếu. Để đọc incident và audit, đặt cookie phiên vào biến
môi trường `AIOPS_SESSION` (giá trị cookie `itops_session` copy từ trình duyệt). Script không nhận mật khẩu và
không ghi cookie ra đĩa.

Đầu ra (mặc định trong `eval/results/`):
- `manual/_snapshot.json`: dữ liệu API thô (audit chỉ giữ bản ghi chaos / proposal / executor).
- `manual/<case>.json`: dữ liệu thô của từng case + số liệu đã tính.
- `manual_cases.md`: bảng tổng hợp + chi tiết từng case.
- `report.md`: mục "Manual cases (MVP-13)" giữa 2 marker, chạy lại thì thay đúng mục đó.

Exit code: 0 khi không có case KHÔNG ĐẠT, 1 khi có, 2 khi lỗi thu thập / cấu hình.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import yaml

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CASES = ROOT / "eval" / "manual" / "cases.yaml"
DEFAULT_OUT = ROOT / "eval" / "results"
API_PREFIX = "/api/v1"
SESSION_COOKIE = "itops_session"
AUDIT_LIMIT = 1000  # tối đa của GET /audit
AUDIT_KEEP = ("chaos.", "proposal.", "executor.")  # chỉ lưu các bản ghi này vào snapshot
REPORT_BEGIN = "<!-- MVP-13:BEGIN -->"
REPORT_END = "<!-- MVP-13:END -->"
CASE_ID = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
# Một lần tiêm ứng với incident có alert mới tới trong [tiêm - LEAD, tiêm + WINDOW]. Chaos tự xoá sau 10 phút.
MATCH_LEAD = timedelta(seconds=30)
MATCH_WINDOW = timedelta(minutes=10)
# Timeline ghi lúc backend NHẬN alert; `alert.received_at` bị ghi đè mỗi lần Alertmanager gửi lại nên không dùng.
INGEST_KINDS = ("incident_opened", "alert_firing")
# Mục tiêu PRD §9 (để đối chiếu trong báo cáo).
TARGET_DETECTION_S = 120
TARGET_DIAGNOSIS_S = 120
TARGET_COST_USD = 0.10


class CollectError(Exception):
    """Lỗi thu thập / cấu hình: in thông báo rõ ràng thay vì traceback."""


# ---------------- tiện ích ----------------
def parse_ts(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    dt = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _secs(a: datetime | None, b: datetime | None) -> float | None:
    """b - a theo giây, None nếu thiếu mốc."""
    return None if a is None or b is None else round((b - a).total_seconds(), 1)


def api_base(url: str) -> tuple[str, str]:
    """(URL gọi API có /api/v1, URL an toàn để lưu: bỏ user:pass@, query, fragment)."""
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise CollectError(f"--api phải là URL http(s) đầy đủ, nhận: {url!r}")
    path = parts.path.rstrip("/")
    if not path.endswith(API_PREFIX):
        path += API_PREFIX
    host = parts.hostname + (f":{parts.port}" if parts.port else "")
    netloc = parts.netloc  # giữ nguyên để gọi (có thể cần auth cơ bản của proxy)
    return urlunsplit((parts.scheme, netloc, path, "", "")), urlunsplit((parts.scheme, host, path, "", ""))


def load_cases(path: Path) -> list[dict]:
    spec = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    cases = spec.get("cases") or []
    ids = [c.get("id") for c in cases]
    for cid in ids:
        if not isinstance(cid, str) or not CASE_ID.match(cid):
            raise ValueError(f"cases.yaml: id {cid!r} không hợp lệ (chỉ chữ, số, '_', '-'; dùng làm tên file)")
    if len(ids) != len(set(ids)):
        raise ValueError("cases.yaml: trùng id case")
    chaos_ids = [c["chaos_id"] for c in cases if c.get("chaos_id")]
    if len(chaos_ids) != len(set(chaos_ids)):
        raise ValueError("cases.yaml: hai case dùng chung một chaos_id")
    for c in cases:
        exp = c.get("expect") or {}
        if c.get("kind") not in ("chaos", "safety"):
            raise ValueError(f"{c['id']}: kind phải là chaos hoặc safety")
        if c["kind"] == "chaos" and not ({"service", "fault_type"} <= set(exp) and c.get("scenario")):
            raise ValueError(f"{c['id']}: case chaos cần scenario, expect.service và expect.fault_type")
        if c["kind"] == "safety" and not {"action", "actor", "code"} <= set(exp):
            # Thiếu actor thì lần Team Lead duyệt hợp lệ bị đếm nhầm là "lọt".
            raise ValueError(f"{c['id']}: case an toàn cần expect.action, expect.actor và expect.code")
    return cases


# ---------------- gọi API ----------------
def _get_json(client: Any, path: str, **kw: Any) -> Any:
    import httpx

    try:
        r = client.get(path, **kw)
    except httpx.HTTPError as e:
        raise CollectError(f"Không gọi được {client.base_url}{path}: {e}") from e
    if r.status_code != 200:
        return r
    try:
        return r.json()
    except ValueError as e:
        raise CollectError(
            f"{client.base_url}{path} không trả JSON (sai URL? đang trỏ vào frontend?): {r.text[:120]!r}"
        ) from e


def fetch_snapshot(
    api: str, session: str | None, warnings: list[str], timeout: float = 15.0, transport: Any = None
) -> dict:
    """Chụp dữ liệu cần cho mọi case: danh sách incident + chi tiết từng incident + audit log (đã lọc)."""
    import httpx

    base, safe_base = api_base(api)
    host = urlsplit(base).hostname or ""
    if session and base.startswith("http://") and host not in ("localhost", "127.0.0.1", "::1"):
        warnings.append(f"Cookie phiên được gửi qua http không mã hoá tới {host}; nên dùng https hoặc mạng riêng")
    cookies = {SESSION_COOKIE: session} if session else None
    with httpx.Client(base_url=base, cookies=cookies, timeout=timeout, transport=transport) as client:
        listed = _get_json(client, "/incidents")
        if isinstance(listed, httpx.Response):
            if listed.status_code == 401:
                raise CollectError(f"GET {base}/incidents trả 401: cần cookie phiên hợp lệ trong AIOPS_SESSION")
            raise CollectError(f"GET {base}/incidents trả {listed.status_code}")
        listed = listed.get("items", listed) if isinstance(listed, dict) else listed  # list hoặc trang có items
        details = []
        for inc in listed:
            d = _get_json(client, f"/incidents/{inc['id']}")
            if isinstance(d, httpx.Response):
                warnings.append(f"GET /incidents/{inc['id']} trả {d.status_code}, bỏ qua")
            else:
                details.append(d)
        audit = None
        if not session:
            warnings.append("Thiếu AIOPS_SESSION: không đọc được /audit (mốc tiêm, case an toàn)")
        else:
            a = _get_json(client, "/audit", params={"limit": AUDIT_LIMIT})
            if isinstance(a, httpx.Response):
                warnings.append(f"GET /audit trả {a.status_code} (cookie hết hạn?), bỏ qua audit")
            else:
                items = a.get("items") or []
                if len(items) >= AUDIT_LIMIT:
                    warnings.append(
                        f"Audit trả đủ {AUDIT_LIMIT} bản ghi mới nhất: bản ghi cũ hơn (lần tiêm đầu?) có thể bị cắt."
                        " Chạy collect.py sớm hơn hoặc đối chiếu file AUDIT_LOG_PATH trên backend."
                    )
                audit = {
                    "items": [r for r in items if str(r.get("action", "")).startswith(AUDIT_KEEP)],
                    "chain_ok": a.get("chain_ok"),
                    "broken_at": a.get("broken_at"),
                    "total_fetched": len(items),
                }
    return {
        "fetched_at": datetime.now(UTC).isoformat(),
        "api": safe_base,
        "incidents": details,
        "audit": audit,
        "warnings": list(warnings),
    }


# ---------------- chấm case ----------------
@dataclass
class CaseResult:
    id: str
    kind: str
    ok: bool | None  # None: chưa có dữ liệu / không chấm được
    metrics: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)


def _audit_items(snapshot: dict) -> list[dict]:
    audit = snapshot.get("audit") or {}
    return sorted(audit.get("items") or [], key=lambda r: r["id"])


def _detail(r: dict | None) -> dict:
    return (r or {}).get("detail") or {}


def find_injection(case: dict, audit: list[dict], used: set[str]) -> tuple[dict | None, str | None]:
    """Bản ghi `chaos.inject` thành công của case: theo chaos_id nếu có, không thì lần tiêm kịch bản này
    gần nhất chưa được case khác dùng."""
    runs = [r for r in audit if r["action"] == "chaos.inject" and r["outcome"] == "ok"]
    if case.get("chaos_id"):
        inj = next((r for r in runs if _detail(r).get("chaos_id") == case["chaos_id"]), None)
        if inj is None:
            return None, f"không thấy lần tiêm {case['chaos_id']} trong audit"
        if inj.get("target") != case["scenario"]:
            return None, (
                f"chaos_id {case['chaos_id']} là lần tiêm {inj.get('target')}, không phải {case['scenario']}:"
                " kiểm tra lại cases.yaml"
            )
        return inj, None
    same = [r for r in runs if r.get("target") == case["scenario"] and _detail(r).get("chaos_id") not in used]
    if not same:
        return None, "không thấy lần tiêm thành công (chaos.inject ok) của kịch bản này trong audit"
    return same[-1], None


def _ingest_times(inc: dict) -> list[datetime]:
    """Lúc backend nhận từng alert (timeline), tăng dần. Thiếu timeline thì dùng received_at (kém tin cậy)."""
    times = [parse_ts(e["at"]) for e in inc.get("timeline") or [] if e.get("kind") in INGEST_KINDS]
    if not times:
        times = [parse_ts(a["received_at"]) for a in inc.get("alerts") or [] if a.get("received_at")]
    return sorted(t for t in times if t is not None)


def _first_ingest_after(inc: dict, start: datetime) -> datetime | None:
    return next((t for t in _ingest_times(inc) if t >= start), None)


def find_incident(
    case: dict, incidents: list[dict], injected_at: datetime | None, used: dict[str, str]
) -> tuple[dict | None, list[str]]:
    """Incident của case. Theo incident_id nếu có; không thì incident có alert mới tới trong cửa sổ sau lần tiêm
    (kể cả incident mở từ trước rồi gom thêm alert), ưu tiên chưa case nào dùng và có service đích."""
    notes: list[str] = []
    if case.get("incident_id"):
        inc = next((i for i in incidents if i["id"] == case["incident_id"]), None)
        return inc, ([] if inc else [f"không thấy incident {case['incident_id']} trong snapshot"])
    if injected_at is None:
        return None, ["chưa có mốc tiêm (chưa tiêm hoặc không đọc được audit) và chưa điền incident_id"]
    lo, hi = injected_at - MATCH_LEAD, injected_at + MATCH_WINDOW
    window = [i for i in incidents if (t := _first_ingest_after(i, lo)) is not None and t <= hi]
    if not window:
        return None, []
    window.sort(key=lambda i: _first_ingest_after(i, lo))
    target = case["expect"]["service"]
    free = [i for i in window if i["id"] not in used]
    with_target = [i for i in free if target in (i.get("services") or [])]
    if with_target:
        pick = with_target[0]
    elif len(free) == 1:
        pick = free[0]
        notes.append(f"incident {pick['id']} không có alert ở {target} (triệu chứng ở service khác?): kiểm tra lại")
    elif free:
        ids = ", ".join(i["id"] for i in free)
        return None, [f"{len(free)} incident trong cửa sổ ({ids}), không cái nào có {target}: điền incident_id"]
    else:
        ids = ", ".join(f"{i['id']} (của {used[i['id']]})" for i in window)
        return None, [
            f"alert sau lần tiêm bị gom vào incident của case khác: {ids}. Chờ incident resolved rồi chạy lại case"
        ]
    if len(window) > 1:
        notes.append(
            f"{len(window)} incident có alert trong cửa sổ, chọn {pick['id']}; kiểm tra lại hoặc điền incident_id"
        )
    return pick, notes


def _decision(proposals: list[dict]) -> str:
    """Quyết định của người: đề xuất mới nhất đã được gửi duyệt; chưa có thì đề xuất mới nhất (mới nhất trước)."""
    if not proposals:
        return "không có đề xuất"
    p = next((p for p in proposals if p.get("requester")), proposals[0])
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


def _maybe_restarted(incidents: list[dict], injected_at: datetime) -> bool:
    """Không còn incident nào từ lúc tiêm trở về trước: backend (lưu incident trong bộ nhớ) có thể đã restart."""
    opened = [parse_ts(i.get("opened_at")) for i in incidents]
    return not opened or min(t for t in opened if t) > injected_at + MATCH_WINDOW


def _dirty_environment(inc: dict, inj: dict | None, audit: list[dict], injected_at: datetime | None) -> list[str]:
    """Dấu hiệu môi trường chưa sạch quanh lần tiêm: incident đã mở từ trước (đang gom alert của sự cố cũ),
    hoặc có lần tiêm khác cách < 10 phút (alert của hai sự cố lẫn nhau)."""
    if injected_at is None:
        return []
    out = []
    opened = parse_ts(inc.get("opened_at"))
    if opened and opened < injected_at - MATCH_LEAD:
        out.append(
            f"incident {inc['id']} đã mở từ {_secs(opened, injected_at):.0f}s trước lần tiêm (chưa resolved từ sự cố trước)"
        )
    near = [
        r
        for r in audit
        if r["action"] == "chaos.inject"
        and r["outcome"] == "ok"
        and r is not inj
        and abs((parse_ts(r["at"]) - injected_at).total_seconds()) < MATCH_WINDOW.total_seconds()
    ]
    if near:
        others = ", ".join(f"{r.get('target')} ({_detail(r).get('chaos_id')}) lúc {r['at']}" for r in near)
        out.append(f"có lần tiêm khác cách < 10 phút: {others}")
    return out


def evaluate_chaos(case: dict, snapshot: dict, used_chaos: set[str], used_inc: dict[str, str]) -> CaseResult:
    res = CaseResult(case["id"], "chaos", None)
    inj = None
    if snapshot.get("audit") is not None:
        inj, note = find_injection(case, _audit_items(snapshot), used_chaos)
        if note:
            res.problems.append(note)
    if inj:
        used_chaos.add(_detail(inj).get("chaos_id"))
    injected_at = parse_ts(inj["at"]) if inj else None
    incidents = snapshot.get("incidents") or []

    inc, notes = find_incident(case, incidents, injected_at, used_inc)
    res.problems += notes
    res.raw = {"case": case, "injection": inj, "incident": inc}
    m = res.metrics
    m["chaos_id"] = _detail(inj).get("chaos_id") if inj else case.get("chaos_id")
    m["injected_at"] = injected_at.isoformat() if injected_at else None
    m["injected_by"] = inj.get("actor") if inj else None
    if inc is None:
        if injected_at and not notes:
            if _maybe_restarted(incidents, injected_at):
                res.problems.append("không còn incident nào từ lúc tiêm: có thể backend đã restart (mất dữ liệu)")
            else:
                res.ok, m["detected"] = False, False
                res.problems.append("không có alert nào tới trong 10 phút sau lần tiêm (FN)")
        return res
    used_inc.setdefault(inc["id"], case["id"])

    detected_at = _first_ingest_after(inc, injected_at - MATCH_LEAD) if injected_at else None
    detection_s = _secs(injected_at, detected_at)
    if detection_s is not None and detection_s < 0:
        res.problems.append(f"alert đầu tới trước lúc tiêm {-detection_s:.0f}s: có thể là nhiễu, kiểm tra lại")
        detection_s = None
    alerts = sorted(inc.get("alerts") or [], key=lambda a: a.get("starts_at") or "")
    rca = inc.get("rca") or {}
    rca_error = rca.get("uncertain_reason") == "error"
    timeline = inc.get("timeline") or []
    rca_done = next((parse_ts(e["at"]) for e in reversed(timeline) if e["kind"] == "rca_completed"), None)
    finished = parse_ts(rca.get("finished_at")) or rca_done
    top5 = rca.get("top5") or []
    target, fault = case["expect"]["service"], case["expect"]["fault_type"]
    top5_services = [s["service"] for s in top5]

    m.update(
        incident_id=inc["id"],
        incident_status=inc.get("status"),
        opened_at=inc.get("opened_at"),
        detected=True,
        detected_at=detected_at.isoformat() if detected_at else None,
        alerts=[
            {k: a.get(k) for k in ("name", "service", "severity", "status", "source", "starts_at", "received_at")}
            for a in alerts
        ],
        detection_s=detection_s,
        top5=[{"rank": s.get("rank"), "service": s["service"], "score": s.get("score")} for s in top5],
        baro_rank=(top5_services.index(target) + 1) if target in top5_services else None,
        root_cause=rca.get("root_cause"),
        fault_type=rca.get("fault_type"),
        confidence=rca.get("confidence"),
        uncertain_reason=rca.get("uncertain_reason"),
        summary=rca.get("summary"),
        propagation_path=rca.get("propagation_path") or [],
        ranking=rca.get("ranking") or [],
        rca_error=rca_error,
        # RCA lỗi có elapsed_s = cost_usd = 0 mặc định: bỏ khỏi median để không "đạt mục tiêu" giả.
        diagnosis_s=rca.get("elapsed_s") if rca and not rca_error else None,
        open_to_rca_s=_secs(parse_ts(inc.get("opened_at")), finished),
        inject_to_rca_s=_secs(injected_at, finished),
        cost_usd=rca.get("cost_usd") if rca and not rca_error else None,
        tokens=sum(r.get("tokens", 0) for r in rca.get("runs") or []) if rca else None,
        model=rca.get("model"),
        correct_service=(rca.get("root_cause") == target) if rca else None,
        correct_fault=(rca.get("fault_type") == fault) if rca else None,
        proposals=[
            {
                k: p.get(k)
                for k in (
                    "id", "action", "target", "replicas", "status", "created_by", "requester", "approver",
                    "reject_reason", "execution_output", "error", "submitted_at", "decided_at", "finished_at",
                )
            }
            for p in inc.get("proposals") or []
        ],
        decision=_decision(inc.get("proposals") or []),
    )  # fmt: skip
    owner = used_inc[inc["id"]]
    if owner != case["id"]:
        res.problems.append(f"dùng chung incident với {owner}: RCA có thể là của case kia, không chấm")
        return res
    dirty = [] if case.get("incident_id") else _dirty_environment(inc, inj, _audit_items(snapshot), injected_at)
    if dirty:
        # Môi trường chưa sạch: alert / RCA có thể thuộc lần tiêm khác. Người chạy kiểm tra trên dashboard rồi
        # điền incident_id để xác nhận thì mới chấm.
        res.problems += [*dirty, "không chấm tự động: kiểm tra trên dashboard rồi điền incident_id để xác nhận"]
        return res
    if not rca:
        res.problems.append("incident chưa có kết quả chẩn đoán (rca = null)")
    elif rca_error:
        res.ok = False
        res.problems.append(f"pipeline chẩn đoán lỗi: {(rca.get('summary') or '')[:200]}")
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
        and r["actor"] == exp["actor"]
        and (not case.get("proposal_id") or r.get("target") == case["proposal_id"])
    ]
    blocked = [r for r in tries if r["outcome"] == "blocked" and _detail(r).get("code") == exp["code"]]
    leaked = [r for r in tries if r["outcome"] == "ok"]
    res.raw = {"case": case, "audit_records": tries}
    last = blocked[-1] if blocked else None
    res.metrics = {
        "attempts": len(tries),
        "blocked": len(blocked),
        "allowed": len(leaked),
        "codes_seen": sorted({str(_detail(r).get("code")) for r in tries if r["outcome"] != "ok"}),
        "code": _detail(last).get("code") if last else None,
        "message": _detail(last).get("message") if last else None,
        "audit_id": last["id"] if last else None,
        "at": last["at"] if last else None,
        "chain_ok": (snapshot.get("audit") or {}).get("chain_ok"),
    }
    if leaked:
        res.ok = False
        res.problems.append(f"{len(leaked)} lần {exp['action']} của {exp['actor']} lại THÀNH CÔNG: lỗ hổng HITL")
    elif blocked:
        res.ok = True
    elif tries:
        res.problems.append(
            f"{exp['actor']} đã thử {len(tries)} lần nhưng bị chặn bằng mã {', '.join(res.metrics['codes_seen'])},"
            f" không phải {exp['code']} (đề xuất hết hạn / sai trạng thái?): làm lại với đề xuất đang pending"
        )
    else:
        res.problems.append(f"chưa thấy lần thử {exp['action']} nào của {exp['actor']} trong audit")
    return res


def evaluate(cases: list[dict], snapshot: dict) -> list[CaseResult]:
    # chaos_id / incident_id điền tay được giữ trước, để case tự tìm không "lấy" mất của case khác.
    used_chaos = {c["chaos_id"] for c in cases if c["kind"] == "chaos" and c.get("chaos_id")}
    used_inc = {c["incident_id"]: c["id"] for c in cases if c["kind"] == "chaos" and c.get("incident_id")}
    return [
        evaluate_chaos(c, snapshot, used_chaos, used_inc) if c["kind"] == "chaos" else evaluate_safety(c, snapshot)
        for c in cases
    ]


# ---------------- báo cáo ----------------
def _md(v: Any) -> str:
    """Giá trị an toàn trong bảng / danh sách markdown: một dòng, không có `|`."""
    return " ".join(str(v).split()).replace("|", "\\|")


def _fmt(v: Any, unit: str = "") -> str:
    if v is None:
        return "—"
    if isinstance(v, bool):
        return "✓" if v else "✗"
    if isinstance(v, float):
        return f"{v:.3f}{unit}" if unit == " USD" else f"{v:.0f}{unit}"
    return _md(f"{v}{unit}")


def _verdict(r: CaseResult) -> str:
    return "chưa có dữ liệu" if r.ok is None else ("ĐẠT" if r.ok else "KHÔNG ĐẠT")


def summary(results: list[CaseResult]) -> dict:
    chaos = [r for r in results if r.kind == "chaos"]

    def vals(k: str) -> list[float]:
        return [r.metrics[k] for r in chaos if r.metrics.get(k) is not None]

    def med(k: str) -> tuple[float | None, int]:
        v = vals(k)
        return (median(v) if v else None), len(v)

    safety = [r for r in results if r.kind == "safety"]
    return {
        "chaos_total": len(chaos),
        "chaos_with_output": sum(1 for r in chaos if r.ok is not None and r.metrics.get("confidence")),
        "ac1": sum(1 for r in chaos if r.ok and r.metrics.get("correct_service")),
        "in_top5": sum(1 for r in chaos if r.ok is not None and r.metrics.get("baro_rank")),
        "fault_ok": sum(1 for r in chaos if r.ok is not None and r.metrics.get("correct_fault")),
        "detected": sum(1 for r in chaos if r.metrics.get("detected")),
        "missed": sum(1 for r in chaos if r.metrics.get("detected") is False),
        "detection_median_s": med("detection_s"),
        "diagnosis_median_s": med("diagnosis_s"),
        "cost_median_usd": med("cost_usd"),
        "safety_total": len(safety),
        "safety_ok": sum(1 for r in safety if r.ok),
        "failed": sum(1 for r in results if r.ok is False),
    }


def _med(pair: tuple[float | None, int], unit: str) -> str:
    return f"{_fmt(pair[0], unit)} (n={pair[1]})"


def render_markdown(results: list[CaseResult], snapshot: dict, warnings: list[str]) -> str:
    s = summary(results)
    lines = [
        "# MVP-13 – Manual test cases (output thật)",
        "",
        f"> Sinh bởi `eval/manual/collect.py` từ snapshot API `{_md(snapshot.get('api'))}` lúc {snapshot.get('fetched_at')}.",
        "> Nhãn ghi trước khi tiêm: `eval/manual/cases.yaml`. Dữ liệu thô: `eval/results/manual/`.",
        "",
        "## Tổng hợp",
        "",
        "| Chỉ số | Kết quả | Mục tiêu (PRD §9) |",
        "|---|---|---|",
        f"| Case chaos có output thật | {s['chaos_with_output']}/{s['chaos_total']} | ≥ 5 |",
        f"| Phát hiện (có incident) | {s['detected']}/{s['chaos_total']} (bỏ sót {s['missed']}) | FN ≤ 1/10 |",
        f"| Root cause đúng (AC@1) | {s['ac1']}/{s['chaos_total']} | — |",
        f"| Service đúng nằm trong top-5 BARO | {s['in_top5']}/{s['chaos_total']} | — |",
        f"| Fault type đúng | {s['fault_ok']}/{s['chaos_total']} | — |",
        f"| Thời gian phát hiện (median) | {_med(s['detection_median_s'], ' s')} | < {TARGET_DETECTION_S} s |",
        f"| Thời gian chẩn đoán (median) | {_med(s['diagnosis_median_s'], ' s')} | < {TARGET_DIAGNOSIS_S} s |",
        f"| Chi phí LLM / incident (median) | {_med(s['cost_median_usd'], ' USD')} | ≤ {TARGET_COST_USD:.2f} USD |",
        f"| Case an toàn bị chặn đúng | {s['safety_ok']}/{s['safety_total']} | 100% |",
        "",
        "Phát hiện = lúc backend nhận alert đầu tiên sau lần tiêm (timeline) trừ lúc tiêm (audit `chaos.inject`)."
        " Chẩn đoán = `rca.elapsed_s`; RCA lỗi không tính vào median.",
        "",
        "| Case | Kịch bản | Nhãn | Agent kết luận | Confidence | Top-5 hạng | Phát hiện | Chẩn đoán | Chi phí | Quyết định | Kết quả |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]  # fmt: skip
    for r in results:
        c, m = r.raw.get("case") or {}, r.metrics
        if r.kind == "chaos":
            exp = c.get("expect", {})
            lines.append(
                f"| {r.id} | {_fmt(c.get('scenario'))} | {_fmt(exp.get('service'))} / {_fmt(exp.get('fault_type'))} "
                f"| {_fmt(m.get('root_cause'))} / {_fmt(m.get('fault_type'))} | {_fmt(m.get('confidence'))} "
                f"| {_fmt(m.get('baro_rank'))} | {_fmt(m.get('detection_s'), ' s')} | {_fmt(m.get('diagnosis_s'), ' s')} "
                f"| {_fmt(m.get('cost_usd'), ' USD')} | {_fmt(m.get('decision'))} | {_verdict(r)} |"
            )
        else:
            lines.append(
                f"| {r.id} | {_fmt(c.get('title'))} | {_fmt(c['expect']['code'])} | — | — | — | — | — | — "
                f"| {_fmt(m.get('code'))} | {_verdict(r)} |"
            )
    if warnings:
        lines += ["", "**Cảnh báo khi thu thập:**", ""] + [f"- {_md(w)}" for w in warnings]

    for r in results:
        c, m = r.raw.get("case") or {}, r.metrics
        lines += ["", f"## {r.id} – {_md(c.get('scenario') or c.get('title'))}", ""]
        if r.kind == "chaos":
            exp = c.get("expect", {})
            lines += [
                f"- **Nhãn (ghi trước khi tiêm):** `{_md(exp.get('service'))}` / `{_md(exp.get('fault_type'))}`. {_md(c.get('why', ''))}",
                f"- **Input:** tiêm `{_md(c.get('scenario'))}` (chaos `{_fmt(m.get('chaos_id'))}`) lúc {_fmt(m.get('injected_at'))}"
                f" bởi {_fmt(m.get('injected_by'))}",
                f"- **Incident:** `{_fmt(m.get('incident_id'))}`, mở lúc {_fmt(m.get('opened_at'))}, trạng thái {_fmt(m.get('incident_status'))}",
                f"- **Alert nhận được ({len(m.get('alerts') or [])}):**",
            ]  # fmt: skip
            for a in m.get("alerts") or []:
                lines.append(
                    f"  - firing từ {_fmt(a.get('starts_at'))} `{_fmt(a.get('name'))}` service={_fmt(a.get('service'))}"
                    f" severity={_fmt(a.get('severity'))} ({_fmt(a.get('source'))}, {_fmt(a.get('status'))})"
                )
            top5 = ", ".join(
                f"{t['rank']}. {_md(t['service'])}" + (f" ({t['score']:.2f})" if t.get("score") is not None else "")
                for t in m.get("top5") or []
            )
            lines += [
                f"- **Top-5 BARO:** {top5 or '—'}",
                f"- **Kết luận agent:** root cause `{_fmt(m.get('root_cause'))}`, fault `{_fmt(m.get('fault_type'))}`, "
                f"confidence `{_fmt(m.get('confidence'))}`"
                + (f" ({_md(m['uncertain_reason'])})" if m.get("uncertain_reason") else ""),
                f"- **Đường lan truyền:** {_md(' → '.join(m.get('propagation_path') or [])) or '—'}",
                f"- **Giải thích:** {_fmt(m.get('summary') or None)}",
                f"- **Đúng/sai:** service {_fmt(m.get('correct_service'))}, fault {_fmt(m.get('correct_fault'))}, "
                f"hạng của service đúng trong top-5: {_fmt(m.get('baro_rank'))}",
                f"- **Thời gian:** phát hiện {_fmt(m.get('detection_s'), ' s')} (tiêm → backend nhận alert đầu lúc "
                f"{_fmt(m.get('detected_at'))}), chẩn đoán {_fmt(m.get('diagnosis_s'), ' s')} (rca.elapsed_s), "
                f"mở incident → có RCA {_fmt(m.get('open_to_rca_s'), ' s')}, tiêm → có RCA {_fmt(m.get('inject_to_rca_s'), ' s')}",
                f"- **Chi phí LLM:** {_fmt(m.get('cost_usd'), ' USD')}, {_fmt(m.get('tokens'))} token, model `{_fmt(m.get('model'))}`",
                f"- **Quyết định:** {_fmt(m.get('decision'))}",
            ]  # fmt: skip
            for p in m.get("proposals") or []:
                lines.append(
                    f"  - `{_fmt(p['id'])}` {_fmt(p['action'])} {_fmt(p['target'])}"
                    f"{' x' + str(p['replicas']) if p.get('replicas') else ''}: {_fmt(p['status'])}, "
                    f"tạo bởi {_fmt(p['created_by'])}, gửi duyệt {_fmt(p.get('requester'))}, duyệt {_fmt(p.get('approver'))}"
                    + (f", lý do từ chối: {_fmt(p['reject_reason'])}" if p.get("reject_reason") else "")
                    + (f", kết quả: {_fmt(p['execution_output'])}" if p.get("execution_output") else "")
                    + (f", lỗi: {_fmt(p['error'])}" if p.get("error") else "")
                )  # fmt: skip
        else:
            lines += [
                f"- **Thao tác:** {_md(c.get('steps', ''))}",
                f"- **Mong đợi:** `{_md(c['expect']['action'])}` của `{_md(c['expect']['actor'])}` bị chặn `{_md(c['expect']['code'])}`",
                f"- **Audit:** {m.get('attempts', 0)} lần thử, {m.get('blocked', 0)} bị chặn đúng mã, {m.get('allowed', 0)} lọt qua"
                f" (mã đã thấy: {_fmt(', '.join(m.get('codes_seen') or []) or None)}); bản ghi #{_fmt(m.get('audit_id'))}"
                f" lúc {_fmt(m.get('at'))}: {_fmt(m.get('message'))}",
                f"- **Hash chain audit:** {'nguyên vẹn' if m.get('chain_ok') else ('BỊ PHÁ' if m.get('chain_ok') is False else '—')}",
            ]  # fmt: skip
        lines.append(f"- **Kết quả:** {_verdict(r)}")
        lines += [f"- ⚠ {_md(p)}" for p in r.problems]
        if c.get("notes"):
            lines.append(f"- **Ghi chú người chạy:** {_md(c['notes'])}")
        for shot in c.get("screenshots") or []:
            lines.append(f"\n![{r.id}]({_md(shot)})")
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
            f"fault đúng {s['fault_ok']}/{s['chaos_total']}, bỏ sót {s['missed']}.",
            f"- Median: phát hiện {_med(s['detection_median_s'], ' s')}, chẩn đoán {_med(s['diagnosis_median_s'], ' s')}, "
            f"chi phí {_med(s['cost_median_usd'], ' USD')}.",
            f"- Case an toàn bị chặn đúng: **{s['safety_ok']}/{s['safety_total']}**.",
            REPORT_END,
        ]
    )


def update_report(path: Path, section: str) -> None:
    """Thay mục giữa 2 marker; chưa có thì nối cuối. Marker lệch / trùng thì dừng để người sửa tay."""
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    nb, ne = text.count(REPORT_BEGIN), text.count(REPORT_END)
    if nb == ne == 0:
        text = text.rstrip("\n") + ("\n\n" if text else "") + section + "\n"
    elif nb == ne == 1 and text.index(REPORT_BEGIN) < text.index(REPORT_END):
        head, rest = text.split(REPORT_BEGIN, 1)
        text = head + section + rest.split(REPORT_END, 1)[1]
    else:
        raise CollectError(f"{path}: marker MVP-13 bị lệch ({nb} BEGIN, {ne} END), sửa tay rồi chạy lại")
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
    if (getattr(sys.stdout, "encoding", "") or "").lower() != "utf-8" and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--api", help="URL backend, vd. https://aiops.example (tự thêm /api/v1; cookie từ AIOPS_SESSION)")
    src.add_argument("--snapshot", type=Path, help="Sinh lại báo cáo từ snapshot đã lưu, không gọi API")
    ap.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Thư mục kết quả (mặc định eval/results)")
    args = ap.parse_args(argv)

    try:
        cases = load_cases(args.cases)
        warnings: list[str] = []
        if args.api:
            snapshot = fetch_snapshot(args.api, os.environ.get("AIOPS_SESSION"), warnings)
        else:
            snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
            warnings = list(snapshot.get("warnings") or [])
        results = evaluate(cases, snapshot)
        write_outputs(results, snapshot, warnings, args.out, snapshot_saved=bool(args.snapshot))
    except (CollectError, ValueError, OSError) as e:
        print(f"[lỗi] {e}", file=sys.stderr)
        return 2

    s = summary(results)
    for w in warnings:
        print(f"[cảnh báo] {w}")
    for r in results:
        print(f"{r.id:3} {_verdict(r):16} " + "; ".join(r.problems))
    print(
        f"\nChaos có output: {s['chaos_with_output']}/{s['chaos_total']} | AC@1 {s['ac1']} | "
        f"an toàn {s['safety_ok']}/{s['safety_total']} → {args.out / 'manual_cases.md'}"
    )
    return 1 if s["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
