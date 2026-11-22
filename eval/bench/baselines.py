"""Baseline Track A (G3-16): BARO của nhóm, BARO và MM-BARO của RCAEval trên đề mù.

Mỗi phương thức nhận thư mục một case đề mù (`data/rcaeval/blind/<ds>/cases/<id>/`) và trả `ranks` theo định
dạng của `rcaeval-agent evaluate`: chuỗi `<service>_<indicator>` hoặc `<service>`, nghi nhất đứng đầu.
Mốc t_A = `alert_time` trong task.json (= inject_time; quyết định 19/11) cho mọi phương thức.

- `baro`: BARO của nhóm (`src/evidence/baro.py`, MVP-08) qua `ReplayDataSource` (G3-15). Mỗi service chỉ còn một
  indicator (metric điểm cao nhất), nên thiệt ở mức service+fault so với hai bản RCAEval giữ mọi metric.
- `baro-rcaeval`: `RCAEval.e2e.baro` trên metrics.csv.
- `mmbaro`: `RCAEval.e2e.mmbaro` (metrics + logts + tracets_err/lat nếu có). Bộ không có log / trace (RE1) = chỉ
  metrics; `main.py` của RCAEval dừng ở bộ này vì thiếu logts.csv.

`baro-rcaeval` và `mmbaro` chuẩn bị dữ liệu đúng các bước `main.py` của RCAEval 1.12.0 (không dùng `standard_window`).
Phần riêng cho TT trong `main.py` chỉ áp cho đường dẫn `mm-tt` / `torai-TT`; các bộ re1..re3 không đi qua nên không có
ở đây. Tham số: mặc định, chưa fit (fit Train / chọn Dev dời W3, cần Hiếu đồng ý).
RCAEval / pandas chỉ import trong hàm (requirements-bench.txt), để import module này không cần chúng.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))



@dataclass(frozen=True)
class CaseResult:
    """Kết quả một case của method có thêm số liệu (agent, G3-17): `ranks` để chấm; `extra` là các trường phụ của
    dòng predictions; `raw` (RCAResult dạng dict) chỉ ghi vào file phụ `.rca.jsonl`."""

    ranks: list[str]
    extra: dict = field(default_factory=dict)
    raw: dict | None = None


Method = Callable[[Path], "list[str] | CaseResult"]
MAX_RANKS = 10  # chỉ cho `baro`: mỗi service một phần tử


class SetupError(RuntimeError):
    """Môi trường chưa đủ để chạy phương thức (thiếu requirements-bench.txt): dừng cả đợt,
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
    """Cùng cách chấm với `src/evidence/ranking.rank_suspects` (điểm service = metric cao nhất quanh alert_time),
    nhưng giữ cả metric thắng để ghi `<service>_<indicator>` cho mức service + fault."""
    from src.datasources.replay import ReplayDataSource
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


def _pandas():
    try:
        import pandas as pd
    except ImportError as exc:
        raise SetupError("thiếu gói bench: pip install -r requirements-bench.txt") from exc
    return pd


def _bench_deps():
    try:
        from RCAEval.e2e import baro, mmbaro
    except ImportError as exc:
        raise SetupError("thiếu gói bench: pip install -r requirements-bench.txt") from exc
    return baro, mmbaro


LENGTH_MIN = 20  # --length mặc định của main.py
METRIC_ROWS = LENGTH_MIN * 60 // 2  # số DÒNG mỗi bên mốc alert
MM_ROWS = LENGTH_MIN * 4 // 2  # logts / tracets: 15 s mỗi dòng


def _around(df, t: int, rows: int):
    """`rows` dòng cuối trước mốc và `rows` dòng đầu từ mốc trở đi (đếm dòng, không đếm giây)."""
    return _pandas().concat([df[df["time"] < t].tail(rows), df[df["time"] >= t].head(rows)], ignore_index=True)


def _read_metrics(case: Path, t: int):
    """Thứ tự như main.py: làm sạch và ffill CẢ file trước, cắt cửa sổ sau (giá trị trước cửa sổ được điền vào)."""
    df = _pandas().read_csv(case / "metrics.csv")
    if "time.1" in df:  # một số case RE1-OB lặp tiêu đề time
        df = df.drop(columns=["time.1"])
    df = df.loc[:, ~df.columns.str.endswith("_latency-50")]
    df = df.replace([float("inf"), float("-inf")], float("nan")).ffill().fillna(0)
    df = _around(df, t, METRIC_ROWS)
    return df.rename(columns={c: c.replace("_latency-90", "_latency") for c in df.columns
                              if c.endswith("_latency-90")})


def _read_logts(case: Path, t: int):
    """Bộ không có log (RE1) → bảng 2 dòng chỉ có `time`: mmnsigma gọi `drop_constant(logts)` đọc dòng đầu của bảng
    nên bảng rỗng gây IndexError (đã gặp trên RE1-OB, 22/11). Với bảng này `drop_constant` giữ `time`, rồi mmnsigma bỏ
    nó → không có tín hiệu log nào."""
    pd = _pandas()
    path = case / "logts.csv"
    if not path.exists():
        return pd.DataFrame({"time": [t - 1, t]})
    return _around(pd.read_csv(path), t, MM_ROWS)


def _read_tracets(case: Path, name: str, t: int):
    """Không có file → bảng rỗng (RCAEval tự bỏ trace). Không ffill ở đây: mmnsigma tự làm."""
    pd = _pandas()
    path = case / f"{name}.csv"
    if not path.exists():
        return pd.DataFrame()
    df = pd.read_csv(path)
    return _around(df, t, MM_ROWS) if len(df) else df


def _baro_rcaeval(case: Path) -> list[str]:
    """`dataset` phải truyền: thiếu thì preprocess của RCAEval không bỏ cột time / cột hằng, `time` đứng hạng 1.
    Giữ đủ hạng: phần tử là metric thô, cắt sẽ làm hụt service ở AC@3 / Avg@5."""
    baro, _ = _bench_deps()
    task = _task(case)
    t = int(task["alert_time"])
    return list(baro(_read_metrics(case, t), t, dataset=task["dataset"])["ranks"])


def _mmbaro(case: Path) -> list[str]:
    _, mmbaro = _bench_deps()
    task = _task(case)
    t = int(task["alert_time"])
    data = {"metric": _read_metrics(case, t), "logts": _read_logts(case, t)}
    for key in ("tracets_err", "tracets_lat"):
        data[key] = _read_tracets(case, key, t)
    return list(mmbaro(data, t, dataset=task["dataset"])["ranks"])


METHODS: dict[str, Method] = {"baro": _baro_ours, "baro-rcaeval": _baro_rcaeval, "mmbaro": _mmbaro}
