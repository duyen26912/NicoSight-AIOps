"""Metric bench RCAEval (G3-16): AC@k, Avg@k mức service và service + indicator; metric chất lượng của agent.

Công thức theo RCAEval 1.12.0 (`benchmark/scoring.py`, `rcaeval-agent evaluate`) để số so được với baseline:
- `ranks` là danh sách chuỗi, đáp án đúng nhất đứng đầu; mỗi phần tử là `<service>` hoặc `<service>_<indicator>`.
- Mức service: `split("_")[0]`, bỏ `-db`, khử trùng lặp giữ thứ tự đầu tiên; so với service gốc (bỏ `-db`).
- Mức indicator: MỖI phần tử chiếm một hạng như `Node(x.split("_")[0], x.split("_")[1] if "_" in x else
  "unknown")`: service trơn thành `<service>_unknown` (không bao giờ khớp), không khử trùng, không bỏ `-db`.
  Đáp án là `<service>_<indicator(fault)>` với delay / loss → latency, disk → diskio (RE1 không có metric disk
  nên disk → latency). RE3 (lỗi mức code f1–f5) không có indicator: case RE3 không tính ở mức indicator.
- AC@k = tỉ lệ case có đáp án trong k phần tử đầu. Case không có prediction tính là trượt.
- Avg@k = (AC@1 + … + AC@k) / k.

Chất lượng output agent (G3-17): `agent_ranks` dựng `ranks` từ RCAResult (root_cause + fault_type → `<service>_<indicator>`,
rồi các service còn lại của ranking); `agent_quality` gộp output hợp lệ, grounding, path validity, cost, thời gian.

Đáp án là dict `{case_id: {case_id, dataset, service, fault, ...}}` (data/rcaeval/answers/<ds>.jsonl).
Chỉ dùng stdlib.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Literal

Level = Literal["service", "indicator"]

FAULT_TO_INDICATOR = {"cpu": "cpu", "mem": "mem", "delay": "latency", "loss": "latency", "disk": "diskio",
                      "socket": "socket"}
KS = (1, 3, 5)
# Lỗi kỹ thuật, không phải kết luận: output không hợp lệ.
# `timeout` / `error` làm `diagnose` trả ranking BARO dự phòng: không được tính là điểm của agent.
INVALID_REASONS = frozenset({"error", "not_implemented", "timeout"})
MAX_AGENT_RANKS = 10


def _norm(name: str) -> str:
    return name.strip().lower()


def _service_of(name: str) -> str:
    return _norm(name).split("_", 1)[0].replace("-db", "")


def service_ranks(ranks: list[str]) -> list[str]:
    out: list[str] = []
    for r in ranks:
        s = _service_of(r)
        if s and s not in out:
            out.append(s)
    return out


def indicator_ranks(ranks: list[str]) -> list[str]:
    """Mỗi phần tử một hạng `<service>_<indicator>` như RCAEval scoring.py; service trơn → `<service>_unknown`."""
    out: list[str] = []
    for r in ranks:
        parts = _norm(r).split("_")
        out.append(f"{parts[0]}_{parts[1] if len(parts) > 1 else 'unknown'}")
    return out


def indicator_for(fault: str, dataset: str) -> str | None:
    """Indicator ứng với fault của đáp án; None nếu fault không có indicator (RE3: f1–f5)."""
    fault = _norm(fault)
    if fault == "disk" and _norm(dataset).startswith("re1"):
        return "latency"
    return FAULT_TO_INDICATOR.get(fault)


def _target(answer: dict, level: Level) -> str | None:
    if level == "service":
        return _norm(answer["service"]).replace("-db", "")
    ind = indicator_for(answer["fault"], answer.get("dataset", ""))
    return f"{_norm(answer['service'])}_{ind}" if ind else None


def _scored(answers: dict[str, dict], level: Level) -> list[str]:
    ids = [cid for cid in sorted(answers) if _target(answers[cid], level) is not None]
    if not ids:
        raise ValueError(f"không có case nào chấm được ở mức {level}")
    return ids


def hits_at_k(ranks: list[str], answer: dict, k: int, *, level: Level) -> bool:
    target = _target(answer, level)
    if target is None:
        return False
    ranked = service_ranks(ranks) if level == "service" else indicator_ranks(ranks)
    return target in ranked[:k]


def hits(preds: dict[str, list[str]], answers: dict[str, dict], k: int, *, level: Level) -> list[bool]:
    """Vector đúng / sai theo case (thứ tự case_id) — đầu vào cho bootstrap / McNemar."""
    return [hits_at_k(preds.get(cid, []), answers[cid], k, level=level) for cid in _scored(answers, level)]


def ac_at_k(preds: dict[str, list[str]], answers: dict[str, dict], k: int, *, level: Level) -> float:
    h = hits(preds, answers, k, level=level)
    return sum(h) / len(h)


def avg_at_k(preds: dict[str, list[str]], answers: dict[str, dict], k: int = 5, *, level: Level) -> float:
    return sum(ac_at_k(preds, answers, j, level=level) for j in range(1, k + 1)) / k


def per_fault_avg5(preds: dict[str, list[str]], answers: dict[str, dict]) -> dict[str, float]:
    """Avg@5 mức service theo từng fault (như `Avg@5-<FAULT>` RCAEval in ra)."""
    groups: dict[str, dict[str, dict]] = defaultdict(dict)
    for cid, a in answers.items():
        groups[_norm(a["fault"])][cid] = a
    return {f: avg_at_k(preds, g, 5, level="service") for f, g in sorted(groups.items())}


def summary(preds: dict[str, list[str]], answers: dict[str, dict]) -> dict:
    """AC@1/3/5 + Avg@5 ở hai mức, Avg@5 theo fault. Mức indicator bỏ qua nếu không case nào có indicator."""
    out: dict = {"n": len(answers), "covered": sum(1 for cid in answers if preds.get(cid))}
    for level in ("service", "indicator"):
        try:
            out[level] = {f"ac@{k}": ac_at_k(preds, answers, k, level=level) for k in KS}
            out[level]["avg@5"] = avg_at_k(preds, answers, 5, level=level)
        except ValueError:
            out[level] = None
    out["avg@5_by_fault"] = per_fault_avg5(preds, answers)
    return out


# ---------------- chất lượng output của agent (RCAResult dạng dict) ----------------
def grounding_rate(rca: dict) -> float | None:
    """|ID evidence agent trích ∩ ID evidence qua grounding| / |ID agent trích|; None nếu agent không trích gì."""
    cited = {i for run in rca.get("runs", []) for i in run.get("evidence_ids", [])}
    if not cited:
        return None
    kept = {e["id"] for e in rca.get("evidence", [])}
    return len(cited & kept) / len(cited)


def path_valid(rca: dict) -> bool:
    return rca.get("uncertain_reason") != "path_invalid" and bool(rca.get("propagation_path"))


def is_valid_output(rca: dict | None) -> bool:
    """Output hợp lệ (tiêu chí CP1 ≥ 24/30): có ranking và không phải lỗi kỹ thuật. Uncertain có ranking vẫn hợp lệ."""
    if not rca:
        return False
    if rca.get("uncertain_reason") in INVALID_REASONS or not rca.get("ranking"):
        return False
    # `diagnose` điền ranking BARO khi investigator không trả ranking: ranking của chính agent nằm ở runs[].ranking
    runs = rca.get("runs") or []
    return not (runs and all("ranking" in r and not r["ranking"] for r in runs))


def agent_ranks(rca: dict | None, dataset: str) -> list[str]:
    """`ranks` của agent từ RCAResult (dict). Output không hợp lệ (timeout / error / không ranking) → `[]`.
    Có `root_cause`: phần tử đầu là `<root>_<indicator(fault_type)>` (không có indicator thì `<root>`), sau đó các
    service của `ranking` khác root theo thứ tự. Không có `root_cause`: nguyên `ranking`. Cắt MAX_AGENT_RANKS."""
    if not is_valid_output(rca):
        return []
    root = rca.get("root_cause")
    if not root:
        return list(rca["ranking"])[:MAX_AGENT_RANKS]
    ind = indicator_for(rca.get("fault_type") or "", dataset)
    ranks = [f"{root}_{ind}" if ind else root]
    ranks += [s for s in rca["ranking"] if s != root]
    return ranks[:MAX_AGENT_RANKS]


def percentile(xs: list[float], q: float) -> float | None:
    """Nearest-rank: `sorted(xs)[ceil(q * n) - 1]`; None nếu rỗng."""
    if not xs:
        return None
    s = sorted(xs)
    return s[max(0, math.ceil(q * len(s)) - 1)]


def _spread(xs: list[float]) -> dict:
    return {"total": round(sum(xs), 6), "p50": percentile(xs, 0.5), "p90": percentile(xs, 0.9)}


def agent_quality(rcas: list[dict | None]) -> dict:
    """Số chất lượng của agent trên một đợt chạy; `None` = case lỗi / chưa chạy (không có RCAResult)."""
    present = [r for r in rcas if r is not None]
    valid = [r for r in present if is_valid_output(r)]
    grounding = [g for r in present if (g := grounding_rate(r)) is not None]
    reasons: dict[str, int] = {}
    for r in rcas:
        key = "missing" if r is None else (r.get("uncertain_reason") or "none")
        reasons[key] = reasons.get(key, 0) + 1
    return {
        "n": len(rcas),
        "valid_outputs": len(valid),
        "grounding_mean": sum(grounding) / len(grounding) if grounding else None,
        "path_valid_rate": sum(path_valid(r) for r in valid) / len(valid) if valid else None,
        "cost_usd": _spread([float(r.get("cost_usd") or 0.0) for r in present]),
        "elapsed_s": _spread([float(r.get("elapsed_s") or 0.0) for r in present]),
        "uncertain_reasons": reasons,
        "rag": rag_quality(present),
    }


def rag_quality(rcas: list[dict]) -> dict:
    """Trích dẫn RAG (G4-08): tỉ lệ case có ≥ 1 citation qua Verifier, số citation theo nguồn, số ID bị Verifier bỏ
    (agent trích ID không có trong kết quả tra cứu của lượt chạy)."""
    by_source: dict[str, int] = {}
    with_cite = dropped = asked = 0
    for r in rcas:
        cites = r.get("citations") or []
        with_cite += bool(cites)
        for c in cites:
            by_source[c.get("source", "?")] = by_source.get(c.get("source", "?"), 0) + 1
        kept = {c.get("ref") for c in cites}
        refs = {ref for run in r.get("runs") or [] for ref in run.get("references") or []}
        asked += len(refs)
        dropped += len(refs - kept)
    return {"with_citation": with_cite, "n": len(rcas), "by_source": by_source, "references": asked,
            "dropped_references": dropped}
