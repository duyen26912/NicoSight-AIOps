"""Baseline Track A (G3-16): BARO của nhóm, BARO và MM-BARO của RCAEval trên đề mù.

Mỗi phương thức nhận thư mục một case đề mù (`data/rcaeval/blind/<ds>/cases/<id>/`) và trả `ranks` theo định
dạng của `rcaeval-agent evaluate`: chuỗi `<service>_<indicator>` hoặc `<service>`, nghi nhất đứng đầu.
Mốc t_A = `alert_time` trong task.json (= inject_time; quyết định 19/11) cho mọi phương thức.

- `baro`: BARO của nhóm (`src/evidence/baro.py`, MVP-08) qua `ReplayDataSource` (G3-15) — baseline báo cáo.
- `baro-rcaeval`: `RCAEval.e2e.baro` trên metrics.csv — bản tham chiếu để kiểm port của nhóm, không báo cáo.
- `mmbaro`: `RCAEval.e2e.mmbaro` (metrics + logts + tracets_err/lat nếu có) — baseline MM-BARO.

Tham số: dùng mặc định, CP1 không có tham số tinh chỉnh (fit Train / chọn Dev: không áp dụng).
RCAEval / pandas chỉ import trong hàm (requirements-bench.txt), để import module này không cần chúng.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

Method = Callable[[Path], list[str]]
MAX_RANKS = 10


class SetupError(RuntimeError):
    """Môi trường chưa đủ để chạy phương thức (thiếu G3-15, thiếu requirements-bench.txt): dừng cả đợt,
    không ghi 0 điểm cho từng case như thể là kết quả thật."""


def _task(case: Path) -> dict:
    return json.loads((case / "task.json").read_text(encoding="utf-8"))


def signal_indicator(signal: str) -> str | None:
    """Tên signal của DataSource → indicator RCAEval; None nếu không có indicator tương ứng (vd. error_ratio)."""
    s = signal.lower()
    if "latency" in s:
        return "latency"
    if s.startswith("cpu"):
        return "cpu"
    if s.startswith("mem"):
        return "mem"
    if s in ("diskio", "socket"):
        return s
    return None


def _baro_ours(case: Path) -> list[str]:
    try:
        from src.datasources.replay import ReplayDataSource
    except ImportError as exc:  # trước khi G3-15 merge, replay.py chưa có ReplayDataSource
        raise SetupError("cần ReplayDataSource (G3-15) để chạy baseline 'baro'") from exc
    from src.evidence.baro import robust_scores

    ds = ReplayDataSource.load(case)
    window = ds.window()
    series = list(ds.metrics(window))
    resources = getattr(ds, "resources", None)
    if callable(resources):
        series += resources(window)
    best: dict[str, tuple[float, str]] = {}
    for m in robust_scores(series, ds.alert_time):
        if m.score > best.get(m.service, (0.0, ""))[0]:
            best[m.service] = (m.score, m.signal)
    ranks: list[str] = []
    for service, (_, signal) in sorted(best.items(), key=lambda kv: (-kv[1][0], kv[0])):
        ind = signal_indicator(signal)
        ranks.append(f"{service}_{ind}" if ind else service)
    return ranks[:MAX_RANKS]


def _bench_deps():
    try:
        import pandas as pd
        from RCAEval.e2e import baro, mmbaro
    except ImportError as exc:
        raise SetupError("thiếu gói bench: pip install -r requirements-bench.txt") from exc
    return pd, baro, mmbaro


def _read_metrics(case: Path):
    pd, _, _ = _bench_deps()

    df = pd.read_csv(case / "metrics.csv")
    df = df.drop(columns=[c for c in df.columns if c.endswith("_latency-50")])
    return df.rename(columns={c: c.removesuffix("-90") for c in df.columns if c.endswith("_latency-90")})


def _baro_rcaeval(case: Path) -> list[str]:
    _, baro, _ = _bench_deps()
    return list(baro(_read_metrics(case), int(_task(case)["alert_time"]))["ranks"])[:MAX_RANKS]


def _mmbaro(case: Path) -> list[str]:
    """Nguồn nào thiếu file thì bỏ khóa đó (RE1 / RE2-SS không có trace). Nếu mmnsigma của RCAEval đòi đủ khóa,
    lỗi rơi vào cột `lỗi` của từng case — kiểm lại khi chạy thật lần đầu."""
    pd, _, mmbaro = _bench_deps()
    task = _task(case)
    data = {"metric": _read_metrics(case)}
    for key in ("logts", "tracets_err", "tracets_lat"):
        if (case / f"{key}.csv").exists():
            data[key] = pd.read_csv(case / f"{key}.csv")
    return list(mmbaro(data, int(task["alert_time"]), dataset=task["dataset"])["ranks"])[:MAX_RANKS]


METHODS: dict[str, Method] = {"baro": _baro_ours, "baro-rcaeval": _baro_rcaeval, "mmbaro": _mmbaro}
