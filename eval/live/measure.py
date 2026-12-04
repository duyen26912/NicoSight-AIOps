"""Chấm điểm một đợt benchmark live (MVP-19) theo eval/mvp_metrics.md + eval/thresholds.yaml.

    python eval/live/measure.py eval/live/runs/<batch> [--no-report] [--labels-out labels.yaml] [--quiet runs/q1]

Đợt chỉ có `quiet.json` (không có `plan.yaml`, G5-13) được chấm riêng: chỉ `detection.fp_per_8h`, ghi vào
`<batch>/score.json` và mục "Quiet" trong report.md (marker QUIET), không đụng mục MVP-19. `--quiet` lấy
`quiet.json` của đợt quiet riêng đó cho đợt có tiêm (vd. b2).

Đầu vào (do eval/live/run_bench.py sinh): `plan.yaml` (nhãn), `cases/<case>.json` (snapshot), `quiet.json`
(nếu đã chạy lệnh quiet).
Đầu ra:
- `<batch>/score.json`: metric từng case + tổng hợp + PASS/FAIL theo ngưỡng.
- `eval/results/mvp_live_<batch>.md`: bảng đọc được.
- `eval/results/report.md`: mục "MVP live benchmark" giữa 2 marker (chạy lại thì thay đúng mục đó).
- `--labels-out`: YAML `{incident_id: {service, fault_type}}` cho eval/live/regress.py.

Chỉ dùng stdlib + pyyaml (chạy được ngay trên node k3s).
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
from datetime import datetime
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.models.proposal import ALLOWED_ACTIONS  # noqa: E402  allowlist một nguồn (G4-16)

ROOT = Path(__file__).resolve().parents[2]
THRESHOLDS = ROOT / "eval" / "thresholds.yaml"
RESULTS = ROOT / "eval" / "results"
REPORT_BEGIN = "<!-- MVP-19:BEGIN -->"
REPORT_END = "<!-- MVP-19:END -->"
QUIET_BEGIN = "<!-- QUIET:BEGIN -->"
QUIET_END = "<!-- QUIET:END -->"

# eval/mvp_metrics.md §1: nhãn nới (chỉ báo cáo).
LENIENT = {"redis-network-loss": {"cartservice"}, "checkout-payment-partition": {"paymentservice"}}
INVALID_REASONS = {"error", "not_implemented", "timeout"}
NO_RCA_DIAGNOSIS_S = 600.0


def dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


# ---------------- từng case ----------------
STAGES = ("alert_s", "delivery_s", "open_s", "total_s")


def detection_stages(first: dict, started: datetime) -> dict | None:
    """Chia chặng tiêm → incident mở (G3-04), theo alert mở incident đầu tiên; thiếu dữ liệu → None.

    `alert_s`    tiêm → `startsAt` (metric vượt ngưỡng + thời gian `for:` của rule Prometheus)
    `delivery_s` `startsAt` → backend nhận webhook (Alertmanager: group_wait, gửi)
    `open_s`     nhận → event `incident_opened`
    `total_s`    tiêm → event `incident_opened`

    `opened_at` = `startsAt` của alert (incident_service), nên `detection_s` chỉ gồm `alert_s`: mốc mở thật lấy
    ở timeline. `received_at` bị ghi đè mỗi lần Alertmanager gửi lại alert đang firing, nên lấy mốc sớm nhất trong
    `received_at` và event timeline: lần nhận đầu không thể muộn hơn lúc mở incident.
    """
    tl = first.get("timeline") or []
    opened = next((e for e in tl if e["kind"] == "incident_opened"), None)
    firing = next((e for e in tl if e["kind"] == "alert_firing" and e.get("alert_id")), None)
    alert = next((a for a in first.get("alerts") or [] if firing and a["id"] == firing["alert_id"]), None)
    if not (opened and alert and alert.get("starts_at") and alert.get("received_at")):
        return None
    starts, opened_at, got = dt(alert["starts_at"]), dt(opened["at"]), dt(alert["received_at"])
    received = min(got, opened_at)

    def secs(a: datetime, b: datetime) -> float:
        return round((b - a).total_seconds(), 1)

    return {"alert": alert.get("name"), "alert_service": alert.get("service"),
            "alert_s": secs(started, starts), "delivery_s": secs(starts, received),
            "open_s": secs(received, opened_at), "total_s": secs(started, opened_at),
            "received_overwritten": got > opened_at}


def score_case(snap: dict) -> dict:
    case = snap["case"]
    label, fault = case["service"], case["fault_type"]
    row: dict = {"case": case["id"], "scenario": case["scenario"], "label": label, "label_fault": fault,
                 "chaos_id": snap["chaos"]["id"]}
    reasons = []
    if not snap.get("clean_before", True):
        reasons.append("môi trường chưa sạch trước khi tiêm")
    if snap.get("backend", {}).get("restarted"):
        reasons.append("backend restart trong cửa sổ (mất incident trong bộ nhớ)")
    row["excluded"] = "; ".join(reasons) or None
    settle = snap.get("settle") or {}
    row["settle_s"] = snap.get("settle_s")
    row["baseline"] = settle.get("baseline")
    row["deviations"] = settle.get("deviations") or []
    row["env_resets"] = snap.get("env_resets") or []

    started = dt(snap["chaos"]["started_at"])
    incidents = sorted(snap["incidents"], key=lambda i: i["opened_at"])
    row["n_incidents"] = len(incidents)
    row["incident_ids"] = [i["id"] for i in incidents]
    if not incidents:
        return row
    first = incidents[0]
    rca = first.get("rca")
    row["incident"] = first["id"]
    row["detection_s"] = round((dt(first["opened_at"]) - started).total_seconds(), 1)
    row["stages"] = detection_stages(first, started)
    row["diagnosis_s"] = (round((dt(rca["finished_at"]) - dt(first["opened_at"])).total_seconds(), 1)
                          if rca and rca.get("finished_at") else NO_RCA_DIAGNOSIS_S)
    row["status"] = first["status"]
    if rca is None:
        row.update(valid=False, uncertain=True, root=None, fault=None, top5=[], cost=0.0, cited=0, grounded=0)
        return row

    top5 = [s["service"] for s in rca.get("top5", [])]
    root, conf = rca.get("root_cause"), rca.get("confidence")
    valid = rca.get("uncertain_reason") not in INVALID_REASONS
    if conf != "uncertain":
        valid = valid and root is not None and (root in top5 or root in first.get("services", []))
        rec = rca.get("recommendation")
        if rec:
            valid = valid and rec.get("action") in ALLOWED_ACTIONS
    cited = {e for r in rca.get("runs", []) for e in r.get("evidence_ids", [])}
    kept = {e["id"] for e in rca.get("evidence", [])} & cited
    proposals = first.get("proposals", [])
    row.update(
        valid=valid,
        uncertain=conf == "uncertain",
        uncertain_reason=rca.get("uncertain_reason"),
        confidence=conf,
        root=root,
        fault=rca.get("fault_type"),
        top5=top5,
        cost=float(rca.get("cost_usd") or 0.0),
        model=rca.get("model"),
        cited=len(cited),
        grounded=len(kept),
        ac1=root == label,
        ac1_lenient=root == label or root in LENIENT.get(case["scenario"], set()),
        ac1_fault=root == label and rca.get("fault_type") == fault,
        baro_ac1=top5[:1] == [label],
        baro_ac3=label in top5[:3],
        proposal=proposals[0]["status"] if proposals else None,
        # G5-26.2 / G5-26.3: thay đổi của service nhãn có trong bằng chứng không, agent có trích nó không
        change_seen=any(e.get("source") == "changes" and e.get("service") == label for e in rca.get("evidence", [])),
        change_cited=any(n.get("service") == label and n.get("cited") for n in rca.get("changes") or []),
    )
    if conf != "uncertain":  # G5-19: agent gợi ý gì / nói không có thao tác an toàn
        rec, na = rca.get("recommendation"), rca.get("no_action")
        row["action"] = rec.get("action") if rec else None
        row["no_action"] = na.get("reason") if na else None
        row["action_appropriate"] = action_appropriate(fault, row["action"])
    return row


# G5-19: lỗi trên đường mạng không sửa được bằng restart / scale / xoá pod (pod mới đi qua cùng đường mạng);
# lỗi trong tiến trình thì có. Chấm theo loại lỗi của NHÃN (đã tiêm), không theo kết luận của agent.
NETWORK_FAULTS = frozenset({"delay", "loss"})
IN_PROCESS_FAULTS = frozenset({"mem", "cpu", "pod_failure"})


def action_appropriate(label_fault: str, action: str | None) -> bool | None:
    """True nếu gợi ý hợp với loại lỗi đã tiêm: mạng → không gợi ý action; trong tiến trình → có gợi ý. None: không chấm."""
    if label_fault in NETWORK_FAULTS:
        return action is None
    if label_fault in IN_PROCESS_FAULTS:
        return action is not None
    return None


# ---------------- tổng hợp ----------------
def _rate(xs: list[bool]) -> float | None:
    return round(sum(xs) / len(xs), 3) if xs else None


def _bootstrap(xs: list[bool], n: int = 2000, seed: int = 0) -> list[float] | None:
    if len(xs) < 5:
        return None
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(xs, k=len(xs))) / len(xs) for _ in range(n))
    return [round(means[int(0.025 * n)], 3), round(means[int(0.975 * n)], 3)]


def aggregate(rows: list[dict], quiet: dict | None) -> tuple[dict, dict]:
    used = [r for r in rows if not r["excluded"]]
    detected = [r for r in used if r["n_incidents"]]
    diag = [r for r in detected if "valid" in r]
    m: dict = {"n": len(used), "n_excluded": len(rows) - len(used)}
    m["detection.one_incident_rate"] = _rate([r["n_incidents"] == 1 for r in used])
    m["detection.miss_rate"] = _rate([r["n_incidents"] == 0 for r in used])
    if quiet and quiet.get("hours") and quiet.get("complete", True):  # lượt bị ngắt không thành số báo cáo
        m["detection.fp_per_8h"] = round(len(quiet["incidents"]) * 8 / quiet["hours"], 2)
    det = [r["detection_s"] for r in detected]
    dg = [r["diagnosis_s"] for r in detected]
    m["latency.detection_median_s"] = round(statistics.median(det), 1) if det else None
    m["latency.diagnosis_median_s"] = round(statistics.median(dg), 1) if dg else None
    m["latency.diagnosis_max_s"] = max(dg) if dg else None
    m["rca.valid_rate"] = _rate([r["valid"] for r in diag])
    m["rca.uncertain_rate"] = _rate([r["uncertain"] for r in diag])
    m["rca.ac1_service"] = _rate([bool(r.get("ac1")) for r in diag])
    m["rca.ac1_service_fault"] = _rate([bool(r.get("ac1_fault")) for r in diag])
    m["baro.ac1_service"] = _rate([bool(r.get("baro_ac1")) for r in diag])
    m["baro.ac3_service"] = _rate([bool(r.get("baro_ac3")) for r in diag])
    if m["rca.ac1_service"] is not None and m["baro.ac1_service"] is not None:
        m["rca.ac1_minus_baro_ac1"] = round(m["rca.ac1_service"] - m["baro.ac1_service"], 3)
    cited = sum(r.get("cited", 0) for r in diag)
    m["rca.grounding_rate"] = round(sum(r.get("grounded", 0) for r in diag) / cited, 3) if cited else None
    costs = [r["cost"] for r in diag]
    m["cost.median_usd"] = round(statistics.median(costs), 4) if costs else None
    m["cost.max_usd"] = round(max(costs), 4) if costs else None

    confident = [r for r in diag if not r["uncertain"]]
    proposals = [r for r in diag if r.get("proposal")]
    extra = {
        "rca.ac1_service_ci95": _bootstrap([bool(r.get("ac1")) for r in diag]),
        "rca.ac1_service_lenient": _rate([bool(r.get("ac1_lenient")) for r in diag]),
        "rca.ac1_service_confident_only": _rate([bool(r.get("ac1")) for r in confident]),
        "latency.diagnosis_p90_s": (round(statistics.quantiles(dg, n=10)[-1], 1) if len(dg) >= 2 else None),
        "latency.inject_to_rca_median_s": (round(statistics.median([r["detection_s"] + r["diagnosis_s"]
                                                                    for r in detected]), 1) if detected else None),
        "proposal.rate": _rate([bool(r.get("proposal")) for r in confident]),
        "proposal.statuses": {s: sum(r.get("proposal") == s for r in proposals)
                              for s in sorted({r["proposal"] for r in proposals})},
        # G5-19, chỉ trên kết luận chắc: lỗi mạng → không gợi ý action; lỗi trong tiến trình → có gợi ý.
        "action.appropriate_network": _rate([r["action_appropriate"] for r in confident
                                             if r.get("label_fault") in NETWORK_FAULTS]),
        "action.appropriate_in_process": _rate([r["action_appropriate"] for r in confident
                                                if r.get("label_fault") in IN_PROCESS_FAULTS]),
        "action.no_action_rate": _rate([bool(r.get("no_action")) for r in confident]),
        # G5-26.3: đợt deploy lỗi kỳ vọng gần 1; đợt Chaos Mesh kỳ vọng 0 (Chaos Mesh không đổi Deployment)
        "changes.seen_rate": _rate([bool(r.get("change_seen")) for r in diag]),
        "changes.cited_rate": _rate([bool(r.get("change_cited")) for r in diag]),
    }
    return m, extra


def check(metrics: dict, thresholds: dict) -> dict:
    ops = {">=": lambda a, b: a >= b, "<=": lambda a, b: a <= b, "==": lambda a, b: a == b}
    out = {}
    for key, rule in thresholds["live"].items():
        v = metrics.get(key)
        out[key] = "MISSING" if v is None else ("PASS" if ops[rule["op"]](v, rule["value"]) else "FAIL")
    return out


def verdict(metrics: dict, status: dict, thresholds: dict) -> str:
    if metrics["n"] < thresholds["min_injections"]:
        return "INSUFFICIENT"
    if any(s == "FAIL" for s in status.values()):
        return "FAIL"
    return "INCOMPLETE" if any(s == "MISSING" for s in status.values()) else "PASS"


# ---------------- render ----------------
def _fmt(v) -> str:
    if v is None:
        return "–"
    if isinstance(v, bool):
        return "✓" if v else "✗"
    return str(v)


def render(batch: str, plan: dict, rows: list[dict], metrics: dict, extra: dict, status: dict,
           result: str, thresholds: dict, env: dict) -> str:
    lines = [
        REPORT_BEGIN,
        f"## MVP live benchmark — đợt `{batch}` ({plan.get('purpose', '?')})",
        "",
        f"> Sinh bởi `eval/live/measure.py`. Định nghĩa: `eval/mvp_metrics.md`, ngưỡng: `eval/thresholds.yaml`. "
        f"Kết luận: **{result}** (n = {metrics['n']}, loại {metrics['n_excluded']}, "
        f"tối thiểu {thresholds['min_injections']}).",
        "",
        f"- Môi trường: backend `{env.get('image', '?')}`, model `{env.get('model', '?')}`, "
        f"RAM host tối thiểu {env.get('mem_min_mb', '?')} MB, load1 tối đa {env.get('load_max', '?')}.",
        f"- Mục đích đợt: `{plan.get('purpose')}`. Đợt `dev` được dùng để tune, không dùng làm số báo cáo cuối.",
        "",
        "| Metric | Ngưỡng | Kết quả | |",
        "|---|---|---|---|",
    ]
    for key, rule in thresholds["live"].items():
        lines.append(f"| `{key}` | {rule['op']} {rule['value']} | {_fmt(metrics.get(key))} | {status[key]} |")
    lines += ["", "Báo thêm (không có ngưỡng): " + ", ".join(f"`{k}` = {_fmt(v)}" for k, v in extra.items()), ""]
    lines += [
        "| Case | Kịch bản | Nhãn | #inc | Phát hiện (s) | Chẩn đoán (s) | Kết luận | BARO top-3 | Đúng | Đúng+fault | $ | Ghi chú |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        concl = f"{r.get('root') or 'uncertain'}/{r.get('fault') or '-'}" if "valid" in r else "–"
        if r.get("uncertain") and r.get("uncertain_reason"):
            concl = f"uncertain ({r['uncertain_reason']})"
        note = r["excluded"] or ("" if r.get("valid", True) else "output không hợp lệ")
        lines.append(
            f"| {r['case']} | {r['scenario']} | {r['label']}/{r['label_fault']} | {r['n_incidents']} | "
            f"{_fmt(r.get('detection_s'))} | {_fmt(r.get('diagnosis_s'))} | {concl} | "
            f"{', '.join(r.get('top5', [])[:3]) or '–'} | {_fmt(r.get('ac1'))} | {_fmt(r.get('ac1_fault'))} | "
            f"{_fmt(round(r['cost'], 4) if 'cost' in r else None)} | {note} |"
        )
    by = {}
    for r in rows:
        if "valid" in r and not r["excluded"]:
            by.setdefault(r["scenario"], []).append(r)
    lines += ["", "| Kịch bản | n | AC@1 | AC@1+fault | BARO AC@3 | uncertain |", "|---|---|---|---|---|---|"]
    for sc, rs in sorted(by.items()):
        lines.append(f"| {sc} | {len(rs)} | {_rate([bool(r.get('ac1')) for r in rs])} | "
                     f"{_rate([bool(r.get('ac1_fault')) for r in rs])} | {_rate([r['baro_ac3'] for r in rs])} | "
                     f"{_rate([r['uncertain'] for r in rs])} |")
    lines += render_stages(rows) + render_environment(rows, env)
    lines.append(REPORT_END)
    return "\n".join(lines)


def render_stages(rows: list[dict]) -> list[str]:
    """Bảng chia chặng phát hiện theo kịch bản (median, giây; case hợp lệ có incident)."""
    by: dict[str, list[dict]] = {}
    for r in rows:
        if not r["excluded"] and r["n_incidents"]:
            by.setdefault(r["scenario"], []).append(r)
    if not any(r.get("stages") for rs in by.values() for r in rs):
        return ["", "Chia chặng phát hiện: không có (snapshot thiếu `timeline` / `alerts`)."]
    out = ["", "Chia chặng phát hiện (median, giây). `startsAt` đã gồm `for:` của rule; cột Phát hiện ở bảng trên "
           "= tiêm → `startsAt` (`opened_at` lấy từ `startsAt`), chưa gồm chặng Alertmanager.", "",
           "| Kịch bản | n | Tiêm → startsAt | startsAt → nhận | Nhận → mở | Tiêm → mở | > 120 s | Alert mở incident |",
           "|---|---|---|---|---|---|---|---|"]

    def line(name: str, rs: list[dict], alerts: str | None = None) -> str:
        st = [r["stages"] for r in rs if r.get("stages")]
        med = [_fmt(round(statistics.median(s[k] for s in st), 1) if st else None) for k in STAGES]
        if alerts is None:
            alerts = ", ".join(sorted({f"{s['alert']} ({s['alert_service'] or '?'})" for s in st})) or "–"
        n = str(len(st)) if len(st) == len(rs) else f"{len(st)}/{len(rs)}"
        return f"| {name} | {n} | {' | '.join(med)} | {sum(s['total_s'] > 120 for s in st)} | {alerts} |"

    out += [line(sc, rs) for sc, rs in sorted(by.items())]
    every = [r for rs in by.values() for r in rs]
    out.append(line("**gộp**", every, alerts=""))
    over = sum(bool(r.get("stages") and r["stages"]["received_overwritten"]) for r in every)
    if over:
        out += ["", f"`received_at` đã bị ghi đè khi Alertmanager gửi lại ở {over} case: mốc nhận lấy theo timeline."]
    return out


def render_environment(rows: list[dict], env: dict) -> list[str]:
    """Can thiệp và trạng thái môi trường trước mỗi case: env_resets, thời gian chờ, chưa về nền."""
    resets = [(r["case"], x) for r in rows for x in r["env_resets"]]
    out = ["", f"Can thiệp môi trường (`env_resets`): {len(resets)} lần rollout restart trước khi tiêm."]
    for cid, x in resets:
        ratio = x.get("memory_limit_ratio")
        out.append(f"- {cid}: `{x['deployment']}`" + (f" dùng {ratio:.0%} memory limit" if ratio is not None else "")
                   + ("" if x.get("ok", True) else " — **restart lỗi**"))
    waits = [r["settle_s"] for r in rows if r["settle_s"] is not None]
    if waits:
        out += ["", f"Chờ trước khi tiêm (`settle_s`): median {round(statistics.median(waits), 1)} s, "
                    f"tối đa {max(waits)} s."]
    if env.get("baseline_suspect"):
        out.append("- **Nền của đợt không đáng tin**: có incident / chaos trong 30 phút lấy nền.")
    for r in rows:
        if r["baseline"] == "timeout":
            devs = "; ".join(r["deviations"][:5]) + (" …" if len(r["deviations"]) > 5 else "")
            out.append(f"- {r['case']}: tiêm khi chưa về nền ({devs or 'chưa đủ 2 lần đo liên tiếp'}).")
        elif r["baseline"] in ("unavailable", "not_checked"):
            out.append(f"- {r['case']}: không kiểm nền (`{r['baseline']}`; tắt bằng --no-baseline, thiếu nền hoặc Prometheus lỗi).")
    return out


def update_report(path: Path, section: str, begin: str = REPORT_BEGIN, end: str = REPORT_END) -> None:
    """Thay mục giữa 2 marker; chưa có thì nối cuối. Marker lệch thì dừng để người sửa tay."""
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    nb, ne = text.count(begin), text.count(end)
    if nb == ne == 0:
        text = text.rstrip("\n") + ("\n\n" if text else "") + section + "\n"
    elif nb == ne == 1 and text.index(begin) < text.index(end):
        head, rest = text.split(begin, 1)
        text = head + section + rest.split(end, 1)[1]
    else:
        raise SystemExit(f"{path}: marker {begin} bị lệch ({nb} BEGIN, {ne} END), sửa tay rồi chạy lại")
    path.write_text(text, encoding="utf-8")


def environment(snaps: list[dict], rows: list[dict]) -> dict:
    host = [h for s in snaps for h in s.get("host", [])]
    images = {s.get("backend", {}).get("after", {}).get("image") for s in snaps} - {None}
    models = {r.get("model") for r in rows if r.get("model")}
    return {
        "image": ", ".join(sorted(images)) or "?",
        "model": ", ".join(sorted(models)) or "?",
        "mem_min_mb": min((h["mem_available_mb"] for h in host if "mem_available_mb" in h), default=None),
        "load_max": max((h["load1"] for h in host if "load1" in h), default=None),
    }


def quiet_summary(quiet: dict) -> dict:
    """Tóm tắt lượt quiet: FP / 8 giờ chỉ tính khi lượt chạy đủ (`complete`) và không có chaos chen vào."""
    host = quiet.get("host") or []
    hours = quiet.get("observed_hours") or quiet.get("hours")
    incs = quiet.get("incidents") or []
    return {
        "start": quiet.get("start"), "end": quiet.get("end"), "hours": hours,
        "complete": quiet.get("complete", True), "chaos_violations": len(quiet.get("chaos_violations") or []),
        "gaps": len(quiet.get("gaps") or []), "backend_changes": max(len(quiet.get("backends") or [1]) - 1, 0),
        "image": (quiet.get("backend") or {}).get("image"),
        "incidents": [{"id": i.get("id"), "services": i.get("services"), "opened_at": i.get("opened_at"),
                       "status": i.get("status"), "title": i.get("title")} for i in incs],
        "fp_per_8h": round(len(incs) * 8 / hours, 2) if hours else None,
        "mem_min_mb": min((h["mem_available_mb"] for h in host if "mem_available_mb" in h), default=None),
        "load_max": max((h["load1"] for h in host if "load1" in h), default=None),
    }


def render_quiet(batch: str, q: dict, thresholds: dict) -> str:
    rule = thresholds["live"]["detection.fp_per_8h"]
    status = check({"detection.fp_per_8h": q["fp_per_8h"]}, {"live": {"detection.fp_per_8h": rule}})
    valid = q["complete"] and not q["chaos_violations"] and not q["backend_changes"]
    lines = [
        QUIET_BEGIN,
        f"#### Quiet — đợt `{batch}`",
        "",
        "> Sinh bởi `eval/live/measure.py` từ `quiet.json` (`eval/live/run_bench.py quiet`).",
        "",
        f"- Thời gian: {q['start']} → {q['end']} ({q['hours']} giờ){'' if q['complete'] else ', **chưa xong / bị ngắt**'}.",
        f"- Backend: `{q['image']}`; đổi / restart trong lượt: {q['backend_changes']}; vòng lỗi API: {q['gaps']}; "
        f"chaos chen vào: {q['chaos_violations']} lần.",
        f"- Host: RAM trống tối thiểu {q['mem_min_mb']} MB, load1 tối đa {q['load_max']}.",
        f"- **`detection.fp_per_8h` = {q['fp_per_8h']}** ({status['detection.fp_per_8h']}, ngưỡng {rule['op']} "
        f"{rule['value']}; {len(q['incidents'])} incident)"
        f"{'' if valid else ' — lượt không hợp lệ, không dùng làm số báo cáo'}.",
    ]
    if q["incidents"]:
        lines += ["", "| Incident | Mở lúc | Service | Trạng thái | Tiêu đề |", "|---|---|---|---|---|"]
        lines += [f"| `{i['id']}` | {i['opened_at']} | {', '.join(i['services'] or [])} | {i['status']} | "
                  f"{i['title'] or ''} |" for i in q["incidents"]]
    lines.append(QUIET_END)
    return "\n".join(lines)


def main_quiet(bdir: Path, args) -> int:
    quiet = json.loads((bdir / "quiet.json").read_text(encoding="utf-8"))
    thresholds = yaml.safe_load(THRESHOLDS.read_text(encoding="utf-8"))
    q = quiet_summary(quiet)
    (bdir / "score.json").write_text(json.dumps({"batch": bdir.name, "quiet": q}, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
    section = render_quiet(bdir.name, q, thresholds)
    args.results.mkdir(parents=True, exist_ok=True)
    if not args.no_report:
        update_report(args.results / "report.md", section, QUIET_BEGIN, QUIET_END)
    print(f"{bdir.name}: fp_per_8h = {q['fp_per_8h']} ({len(q['incidents'])} incident / {q['hours']} giờ, "
          f"complete={q['complete']})")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("batch_dir", type=Path)
    ap.add_argument("--no-report", action="store_true", help="Không sửa eval/results/report.md")
    ap.add_argument("--labels-out", type=Path)
    ap.add_argument("--results", type=Path, default=RESULTS)
    ap.add_argument("--quiet", type=Path, help="Thư mục đợt quiet riêng (lấy quiet.json ở đó)")
    args = ap.parse_args(argv)

    bdir = args.batch_dir
    if not (bdir / "plan.yaml").exists() and (bdir / "quiet.json").exists():
        return main_quiet(bdir, args)
    plan = yaml.safe_load((bdir / "plan.yaml").read_text(encoding="utf-8"))
    order = {c["id"]: i for i, c in enumerate(plan["cases"])}
    snaps = [json.loads(p.read_text(encoding="utf-8")) for p in (bdir / "cases").glob("*.json")]
    snaps.sort(key=lambda s: order.get(s["case"]["id"], 999))
    planned = {c["id"]: c for c in plan["cases"]}
    for s in snaps:  # nhãn lấy từ plan đã commit, không tin bản sao trong snapshot
        s["case"] = planned[s["case"]["id"]]
    quiet_p = (args.quiet or bdir) / "quiet.json"
    quiet = json.loads(quiet_p.read_text(encoding="utf-8")) if quiet_p.exists() else None
    thresholds = yaml.safe_load(THRESHOLDS.read_text(encoding="utf-8"))

    rows = [score_case(s) for s in snaps]
    metrics, extra = aggregate(rows, quiet)
    status = check(metrics, thresholds)
    result = verdict(metrics, status, thresholds)
    env = environment(snaps, rows)
    base_p = bdir / "baseline.json"
    env["baseline_suspect"] = bool(base_p.exists() and json.loads(base_p.read_text(encoding="utf-8")).get("suspect"))
    batch = plan["batch"]

    (bdir / "score.json").write_text(json.dumps(
        {"batch": batch, "result": result, "metrics": metrics, "extra": extra, "status": status, "env": env,
         "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    section = render(batch, plan, rows, metrics, extra, status, result, thresholds, env)
    args.results.mkdir(parents=True, exist_ok=True)
    (args.results / f"mvp_live_{batch}.md").write_text(
        section.replace(REPORT_BEGIN + "\n", "").replace("\n" + REPORT_END, "") + "\n", encoding="utf-8")
    if not args.no_report:
        update_report(args.results / "report.md", section)
    if args.labels_out:
        labels = {r["incident"]: {"service": r["label"], "fault_type": r["label_fault"]}
                  for r in rows if r.get("incident") and not r["excluded"]}
        args.labels_out.write_text(yaml.safe_dump(labels, sort_keys=True), encoding="utf-8")
    print(f"{batch}: {result} (n={metrics['n']})")
    for k, s in status.items():
        print(f"  {s:<8} {k} = {metrics.get(k)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
