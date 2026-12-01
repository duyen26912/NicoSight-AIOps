"""G4-01: quét tham số detector bất thường (`src/evidence/anomaly.py`) trên Train, chọn trên Dev (offline, RCAEval).

    python eval/bench/anomaly_fit.py --split train [--limit N] [--grid-z 6,8,10]  # lưới z × k × rel_floor × lmd, top 3
    python eval/bench/anomaly_fit.py --split dev [--configs <file train .json | list cấu hình .json>]

Tập giữ kín (test, generalization) bị từ chối, mã thoát 2. Dev không có `--configs` → lấy top 3 của lần chạy Train
đủ split mới nhất trong `--out`.

Ra (không bao giờ ghi đè): `eval/results/anomaly-fit-<split>-<UTC ts>.json` (kèm git sha) và, khi không có `--limit`,
bảng trong `eval/results/report.md` giữa `<!-- G4-01:BEGIN -->` / `<!-- G4-01:END -->` (ngoài mốc không đổi).

Cách đo (quyết định của ticket):
- Đọc case bằng `ReplayDataSource.load(before=24 h, after=horizon + 30 s)` rồi `ds.metrics(ds.window())`: `window()` kẹp vào
  khoảng có dữ liệu, tránh bucket 0 giả của `request_rate` (replay điền 0 từ `window.start`). Mỗi chuỗi được
  `anomaly.resample` về 30 s trước khi trượt `detect` tại từng bucket.
- `baseline_minutes` KHÔNG fit offline: đoạn trước inject của RCAEval ngắn (~10 phút), nên offline dùng mọi dữ liệu có
  trước điểm đánh giá (`baseline_minutes` = 24 h), tối thiểu `min_baseline_points`; live giữ 45 phút theo ticket.
  Lưới gồm `z_threshold` ∈ {4, 6, 8, 10} (đổi bằng `--grid-z`) × `consecutive` ∈ {2, 3, 4} × `rel_floor` ∈
  {0, 0.5, 1, 2} × `latency_min_delta` ∈ {0.05, 0.1, 0.2} s (144 cấu hình; `rel_floor` = sàn tương đối,
  `latency_min_delta` = độ lệch tối thiểu của latency, xem docstring `src/evidence/anomaly.py`). Median latency của
  RCAEval chỉ vài ms nên r ≤ 0,2 không có tác dụng (r · median < scale_floor 0,02 s); lưới r vì vậy lên tới 2. Cấu
  hình cũ thiếu trường (file `--configs`, kết quả Train trước đây) được đọc là `rel_floor` = 0,
  `latency_min_delta` = None (= 0,05 của `SIGNAL_RULES`).
- Một "báo động" = lần đầu (service, signal) chuyển sang firing (cùng dedup với live); hết firing rồi firing lại là
  báo động mới. Thời điểm báo = đầu bucket cuối + 30 s (lúc bucket đó đủ dữ liệu). Như live, khi đang firing baseline
  đóng băng: `detect(..., baseline_end=first_seen)` với `first_seen` của lần firing hiện tại, nên sự cố kéo dài không
  bị baseline nuốt dần rồi hết firing / firing lại. Hết firing ngay khi `detect` trả None (live cần vài chu kỳ bình
  thường mới resolve; offline giữ quy tắc đơn giản này).
- Báo lúc ≤ inject: mỗi báo động = 1 FP; `normal_hours` = số mốc (hợp mọi chuỗi) có điểm đánh giá đủ baseline và báo
  xong trước inject × 30 s. Báo trong (inject, inject + horizon]: `detected` chỉ khi có báo động trên service KHÔNG
  báo động trước inject; `latency_s` = báo động đầu như thế − inject; `root_alarmed` = root service (đáp án, chỉ dùng
  trong eval) nằm trong `alarmed_services` (các service được tính đó). Báo sau horizon bỏ qua.
- FP offline chỉ để tham khảo (ít giờ bình thường; latency p90 1 s/mẫu khác p99 `:2m` ở live); tiêu chí FP thật là
  CP5b.
- Chọn: Train xếp (FP/giờ ≤ 0,125 trước; nếu không đạt thì FP thấp trước), rồi detection rate giảm, latency median
  tăng, z cao hơn, rồi `rel_floor` nhỏ hơn, rồi `latency_min_delta` nhỏ hơn; ≤ 3 cấu hình chạy Dev. Dev: trong các
  cấu hình FP/giờ ≤ 0,125 chọn detection rate cao nhất (hòa → FP thấp hơn, rồi z cao hơn, rồi `rel_floor` nhỏ hơn,
  rồi `latency_min_delta` nhỏ hơn); không cấu hình nào đạt → FP thấp nhất, ghi rủi ro. Hai trục mới phá hòa về phía
  giá trị nhỏ: trục không đổi số đo nào trên bộ dữ liệu thì kết quả chọn hiện rel_floor = 0 / min_delta mặc định
  thay vì một giá trị lớn không có tác dụng. Hòa hết thì giữ thứ tự lưới (sort ổn định).
- Báo thêm median latency theo bộ (median của median từng case, ms) và, cho top 3 Train / cấu hình chọn Dev, ngưỡng
  chênh hiệu lực theo bộ = max(z · max(scale_floor, r · med), max(min_delta, r · med)) với med của bộ đó. Đây là
  CẬN DƯỚI của độ lệch tuyệt đối cần để báo (MAD lớn hơn thì thang chia lớn hơn, ngưỡng cao hơn).
- Báo theo bộ (`re1-ob`, `re2-ss`, `re2-ob`) và theo tín hiệu có mặt (Train không có traces → chỉ latency).
- In thêm cho CP2a mỗi case: độ dài đoạn trước inject, số phút có điểm đánh giá (= đoạn trước inject −
  `min_baseline_points` · 30 s), tín hiệu có mặt, median / max của latency (để đoán đơn vị s hay ms).
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (str(HERE), str(ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import splits  # noqa: E402

from src.datasources.base import MetricSeries  # noqa: E402
from src.datasources.replay import ReplayDataSource  # noqa: E402
from src.evidence import anomaly  # noqa: E402
from src.evidence.anomaly import AnomalyParams  # noqa: E402

RESULTS = ROOT / "eval/results"
REPORT = RESULTS / "report.md"
START, END = "<!-- G4-01:BEGIN -->", "<!-- G4-01:END -->"
HELD_OUT = ("test", "generalization")
GRID_Z = (4.0, 6.0, 8.0, 10.0)
GRID_K = (2, 3, 4)
GRID_REL = (0.0, 0.5, 1.0, 2.0)
GRID_LMD = (0.05, 0.1, 0.2)
FP_PER_HOUR_MAX = 0.125
TOP_N = 3
STEP_S = 30
HORIZON = timedelta(minutes=5)
OFFLINE_BEFORE = timedelta(hours=24)  # nạp rộng về trước: dùng mọi dữ liệu có trước inject
# nạp dư một bước sau horizon: `resample` bỏ bucket cuối cụt, nên bucket kết thúc đúng inject + horizon cần dữ liệu
# phủ tới hết nó; báo động sau inject + horizon vẫn bị cắt trong `_scan_case`.
OFFLINE_AFTER = HORIZON + timedelta(seconds=STEP_S)
OFFLINE_BASELINE_MINUTES = 24 * 60
LATENCY = "latency_p99_seconds"
LIVE_NOTE = ("Sàn tuyệt đối fit trên RE1-OB (latency-90, 1 s/mẫu, median 5–10 ms) KHÔNG chuyển thẳng sang live "
             "(p99 `:2m`, từ ms tới trăm ms). Mặc định live chỉ chốt sau Dev (RE2-OB) và đo staging (CP5b).")
EFF_NOTE = "cận dưới; MAD lớn hơn thì cao hơn"
FP_NOTE = ("FP offline chỉ để tham khảo (ít giờ bình thường; latency p90 1 s/mẫu khác p99 `:2m` ở live); "
           "tiêu chí FP thật là CP5b.")


@dataclass(frozen=True)
class CaseResult:
    fp_alarms: int
    normal_hours: float
    detected: bool
    latency_s: float | None
    alarmed_services: list[str]
    root_alarmed: bool


@dataclass(frozen=True)
class _Alarm:
    at: datetime
    service: str
    signal: str


def _evaluable(samples: Sequence, i: int, params: AnomalyParams) -> bool:
    """Bucket i có đủ baseline để `detect` đánh giá không (cùng quy tắc cửa sổ như `detect`, baseline_end=None)."""
    first = i - params.consecutive + 1
    if first < 0:
        return False
    end = samples[first].ts
    start = end - timedelta(minutes=params.baseline_minutes)
    n = sum(1 for s in samples[:first] if start <= s.ts < end and math.isfinite(s.value))
    return n >= params.min_baseline_points


def _scan_case(series: list[MetricSeries], inject: datetime, params: AnomalyParams, step_s: int,
               horizon: timedelta) -> tuple[list[_Alarm], dict[str, set[datetime]]]:
    """Trượt `detect` trên từng chuỗi đã resample. Trả các báo động (≤ inject + horizon) và, theo tín hiệu, các mốc
    đánh giá được trước inject."""
    step = timedelta(seconds=step_s)
    alarms: list[_Alarm] = []
    normal: dict[str, set[datetime]] = {}
    for raw in series:
        rs = anomaly.resample(raw, step_s)
        samples = rs.samples
        first_seen: datetime | None = None  # khác None = đang firing; baseline đóng băng ở đây như live
        for i, s in enumerate(samples):
            at = s.ts + step
            if at > inject + horizon:
                break
            if at <= inject and _evaluable(samples, i, params):
                normal.setdefault(rs.signal, set()).add(s.ts)
            det = anomaly.detect(MetricSeries(rs.service, rs.signal, samples[: i + 1]), params,
                                 baseline_end=first_seen)
            if det is not None and first_seen is None:
                alarms.append(_Alarm(at, rs.service, rs.signal))
                first_seen = det.first_seen
            elif det is None:
                first_seen = None
    return alarms, normal


def _result(alarms: list[_Alarm], normal: set[datetime], inject: datetime, step_s: int,
            root_service: str | None) -> CaseResult:
    pre = [a for a in alarms if a.at <= inject]
    noisy = {a.service for a in pre}
    post = sorted((a for a in alarms if a.at > inject and a.service not in noisy), key=lambda a: a.at)
    services = sorted({a.service for a in post})
    return CaseResult(
        fp_alarms=len(pre),
        normal_hours=len(normal) * step_s / 3600,
        detected=bool(post),
        latency_s=(post[0].at - inject).total_seconds() if post else None,
        alarmed_services=services,
        root_alarmed=root_service is not None and root_service in services,
    )


def evaluate_case(series: list[MetricSeries], inject: datetime, params: AnomalyParams, step_s: int = STEP_S,
                  horizon: timedelta = HORIZON, root_service: str | None = None) -> CaseResult:
    """FP trước inject và phát hiện sau inject của một case (quy tắc ở docstring module)."""
    alarms, normal = _scan_case(series, inject, params, step_s, horizon)
    return _result(alarms, set().union(*normal.values()), inject, step_s, root_service)


def evaluate_case_by_signal(series: list[MetricSeries], inject: datetime, params: AnomalyParams,
                            step_s: int = STEP_S, horizon: timedelta = HORIZON,
                            root_service: str | None = None) -> dict[str, CaseResult]:
    """{"all": như `evaluate_case`, <signal>: chỉ xét báo động của tín hiệu đó}; một lần trượt cho cả hai."""
    alarms, normal = _scan_case(series, inject, params, step_s, horizon)
    out = {"all": _result(alarms, set().union(*normal.values()), inject, step_s, root_service)}
    for sig in sorted({s.signal for s in series}):
        out[sig] = _result([a for a in alarms if a.signal == sig], normal.get(sig, set()), inject, step_s,
                           root_service)
    return out


def aggregate(results: list[CaseResult]) -> dict:
    n = len(results)
    hours = sum(r.normal_hours for r in results)
    fp = sum(r.fp_alarms for r in results)
    lats = [r.latency_s for r in results if r.detected and r.latency_s is not None]
    return {
        "n": n,
        "fp_alarms": fp,
        "normal_hours": round(hours, 4),
        "fp_per_hour": fp / hours if hours > 0 else None,
        "detection_rate": sum(r.detected for r in results) / n if n else None,
        "latency_median_s": median(lats) if lats else None,
        "root_alarm_rate": sum(r.root_alarmed for r in results) / n if n else None,
    }


def _fp_ok(row: dict) -> bool:
    return row["fp_per_hour"] is not None and row["fp_per_hour"] <= FP_PER_HOUR_MAX


def _num(x: float | None, missing: float) -> float:
    return missing if x is None else x


def _rel(cfg: dict) -> float:
    """`rel_floor` của cấu hình; cấu hình cũ (trước khi có sàn tương đối) → 0."""
    return float(cfg.get("rel_floor", 0.0))


def _lmd(cfg: dict) -> float | None:
    """`latency_min_delta` của cấu hình; cấu hình cũ → None (= min_delta của `SIGNAL_RULES`)."""
    v = cfg.get("latency_min_delta")
    return None if v is None else float(v)


def _lmd_eff(cfg: dict) -> float:
    v = _lmd(cfg)
    return anomaly.SIGNAL_RULES[LATENCY].min_delta if v is None else v


def rank_train(rows: list[dict]) -> list[dict]:
    """FP/giờ ≤ 0,125 trước (không đạt: FP thấp trước), detection rate giảm, latency median tăng, z cao hơn,
    `rel_floor` nhỏ hơn, `latency_min_delta` nhỏ hơn."""
    def key(r: dict):
        ok = _fp_ok(r)
        return (not ok, 0.0 if ok else _num(r["fp_per_hour"], math.inf), -_num(r["detection_rate"], 0.0),
                _num(r["latency_median_s"], math.inf), -r["params"]["z_threshold"], _rel(r["params"]), _lmd_eff(r["params"]))
    return sorted(rows, key=key)


def top_configs(ranked: list[dict], n: int = TOP_N) -> list[dict]:
    return [dict(r["params"]) for r in ranked[:n]]


def select_dev(rows: list[dict]) -> dict:
    """Detection rate Dev cao nhất trong các cấu hình FP/giờ ≤ 0,125 (hòa → FP thấp hơn, rồi z cao hơn, rồi
    `rel_floor` nhỏ hơn, rồi `latency_min_delta` nhỏ hơn); không có cấu hình đạt → FP thấp nhất, kèm `risk`."""
    ok = [r for r in rows if _fp_ok(r)]
    if ok:
        best = max(ok, key=lambda r: (_num(r["detection_rate"], 0.0), -r["fp_per_hour"], r["params"]["z_threshold"],
                                      -_rel(r["params"]), -_lmd_eff(r["params"])))
        return {"params": dict(best["params"]), "risk": None}
    best = min(rows, key=lambda r: (_num(r["fp_per_hour"], math.inf), -_num(r["detection_rate"], 0.0),
                                    -r["params"]["z_threshold"], _rel(r["params"]), _lmd_eff(r["params"])))
    return {"params": dict(best["params"]),
            "risk": f"không cấu hình nào FP/giờ ≤ {FP_PER_HOUR_MAX} trên Dev: chọn FP thấp nhất"}


# ---------- CLI ----------


def git_hash() -> str:
    """Như `run_bench.git_hash` (không import run_bench để khỏi kéo theo agent / LLM)."""
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()

    try:
        commit = git("rev-parse", "--short", "HEAD")
        dirty = git("status", "--porcelain", "--untracked-files=all", "--", ".", ":(exclude)eval/predictions",
                    ":(exclude)eval/results", ":(exclude)data")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return f"{commit}-dirty" if dirty else commit


def _unique(out: Path, stem: str) -> Path:
    path, i = out / f"{stem}.json", 2
    while path.exists():
        path, i = out / f"{stem}-{i}.json", i + 1
    return path


def grid(z_values: Sequence[float] = GRID_Z) -> list[dict]:
    return [{"z_threshold": float(z), "consecutive": k, "rel_floor": r, "latency_min_delta": d}
            for z in z_values for k in GRID_K for r in GRID_REL for d in GRID_LMD]


def parse_grid_z(text: str) -> tuple[float, ...]:
    """`--grid-z`: danh sách z cách nhau bởi dấu phẩy, ví dụ "6,8,10"."""
    vals = tuple(float(x) for x in text.split(",") if x.strip())
    if not vals:
        raise ValueError("--grid-z cần ít nhất một giá trị z")
    return vals


def latency_median_by_dataset(probes: dict[str, dict]) -> dict[str, float | None]:
    """Median (theo bộ) của median latency từng case, đổi sang ms; bộ không có latency → None."""
    by: dict[str, list[float]] = {}
    for pr in probes.values():
        vals = by.setdefault(pr["dataset"], [])
        if pr.get("latency_median") is not None:
            vals.append(pr["latency_median"])
    return {ds: (median(v) * 1000 if v else None) for ds, v in sorted(by.items())}


def effective_min_delta_ms(cfg: dict, med_s: float | None) -> float | None:
    """Cận dưới độ lệch tuyệt đối (ms) để latency báo với baseline median `med_s` (giây): coi MAD = 0 nên thang chia
    = max(scale_floor, r · med); MAD lớn hơn thì ngưỡng cao hơn."""
    if med_s is None:
        return None
    rule = anomaly.SIGNAL_RULES[LATENCY]
    r = _rel(cfg) * abs(med_s)
    return max(float(cfg["z_threshold"]) * max(rule.scale_floor, r), max(_lmd_eff(cfg), r)) * 1000


def _effective_by_dataset(cfg: dict, med_ms: dict[str, float | None]) -> dict[str, float | None]:
    return {ds: effective_min_delta_ms(cfg, None if m is None else m / 1000) for ds, m in med_ms.items()}


def _params(cfg: dict) -> AnomalyParams:
    return AnomalyParams(z_threshold=float(cfg["z_threshold"]), consecutive=int(cfg["consecutive"]),
                         baseline_minutes=OFFLINE_BASELINE_MINUTES, rel_floor=_rel(cfg),
                         latency_min_delta=_lmd(cfg))


def load_configs(path: Path) -> list[dict]:
    """File kết quả Train (lấy `top3`) hoặc list [{z_threshold, consecutive[, rel_floor, latency_min_delta]}, ...];
    thiếu rel_floor → 0, thiếu latency_min_delta → None."""
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data["top3"] if isinstance(data, dict) else data
    return [{"z_threshold": float(c["z_threshold"]), "consecutive": int(c["consecutive"]), "rel_floor": _rel(c),
             "latency_min_delta": _lmd(c)} for c in items]


def latest_results(out: Path) -> dict[str, dict]:
    """Kết quả đủ split (không --limit) mới nhất của mỗi split."""
    latest: dict[str, tuple[tuple, dict]] = {}
    for f in out.glob("anomaly-fit-*.json"):
        r = json.loads(f.read_text(encoding="utf-8"))
        if r.get("limit") is not None or not r.get("probe"):  # --limit, hoặc không case nào chạy được
            continue
        rank = (r["created"], f.stat().st_mtime_ns, f.name)
        if r["split"] not in latest or rank > latest[r["split"]][0]:
            latest[r["split"]] = (rank, r)
    return {k: v[1] for k, v in latest.items()}


def _probe(series: list[MetricSeries], inject: datetime, params: AnomalyParams) -> dict:
    """Số cho CP2a: đoạn trước / sau inject, phút đánh giá được, tín hiệu, median / max latency (đơn vị s hay ms)."""
    stamps = [s.ts for m in series for s in m.samples]
    pre = max(0.0, (inject - min(stamps)).total_seconds()) if stamps else 0.0
    post = max(0.0, (max(stamps) - inject).total_seconds()) if stamps else 0.0
    lat = [s.value for m in series if m.signal == LATENCY for s in m.samples if math.isfinite(s.value)]
    return {
        "pre_inject_minutes": round(pre / 60, 2),
        "post_inject_minutes": round(post / 60, 2),
        "eval_minutes_before_inject": round(max(0.0, pre - params.min_baseline_points * STEP_S) / 60, 2),
        "signals": sorted({m.signal for m in series}),
        "services": len({m.service for m in series}),
        "latency_median": median(lat) if lat else None,
        "latency_max": max(lat) if lat else None,
    }


def _fmt(x, nd: int = 3) -> str:
    return "—" if x is None else f"{x:.{nd}f}"


def run(split: str, configs: list[dict], *, answers: dict[str, dict], blind: Path, out: Path,
        limit: int | None = None) -> Path:
    if limit is not None and limit < 1:
        raise ValueError("--limit phải ≥ 1")
    ids = sorted(answers)[:limit] if limit is not None else sorted(answers)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    commit = git_hash()
    per_cfg: list[list[tuple[str, str, dict[str, CaseResult]]]] = [[] for _ in configs]
    probes: dict[str, dict] = {}
    errors: dict[str, str] = {}
    for n, cid in enumerate(ids, 1):
        ans = answers[cid]
        try:
            ds = ReplayDataSource.load(splits.case_dir(ans, blind), before=OFFLINE_BEFORE, after=OFFLINE_AFTER)
            series = ds.metrics(ds.window())
            inject = ds.alert_time
            probe = {"dataset": ans["dataset"], **_probe(series, inject, _params(configs[0]))}
            done = [evaluate_case_by_signal(series, inject, _params(cfg), root_service=ans.get("service"))
                    for cfg in configs]
        except Exception as exc:  # một case lỗi không dừng cả đợt; không tính vào số
            errors[cid] = f"{type(exc).__name__}: {exc}"[:500]
            print(f"[{n}/{len(ids)}] {cid}: LỖI {errors[cid]}")
            continue
        probes[cid] = probe  # chỉ ghi khi mọi cấu hình chạy xong: các cấu hình luôn cùng tập case
        for j, r in enumerate(done):
            per_cfg[j].append((cid, ans["dataset"], r))
        print(f"[{n}/{len(ids)}] {cid} ({ans['dataset']}): trước inject {probe['pre_inject_minutes']} phút, "
              f"đánh giá được {probe['eval_minutes_before_inject']} phút, sau inject {probe['post_inject_minutes']} "
              f"phút, tín hiệu {probe['signals']}, latency median / max = {_fmt(probe['latency_median'], 4)} / "
              f"{_fmt(probe['latency_max'], 4)}")

    rows = []
    for cfg, cases in zip(configs, per_cfg, strict=True):
        row = {"params": cfg, **aggregate([r["all"] for _, _, r in cases])}
        row["by_dataset"] = {ds: aggregate([r["all"] for _, d, r in cases if d == ds])
                             for ds in sorted({d for _, d, _ in cases})}
        row["by_signal"] = {sig: aggregate([r[sig] for _, _, r in cases if sig in r])
                            for sig in sorted({s for _, _, r in cases for s in r if s != "all"})}
        row["cases"] = {cid: asdict(r["all"]) for cid, _, r in cases}
        rows.append(row)
    result = {"split": split, "git": commit, "created": stamp, "limit": limit, "step_s": STEP_S,
              "horizon_s": HORIZON.total_seconds(), "baseline_minutes_offline": OFFLINE_BASELINE_MINUTES,
              "n_cases": len(ids), "errors": errors, "probe": probes,
              "signals_by_dataset": {ds: sorted({s for p in probes.values() if p["dataset"] == ds
                                                 for s in p["signals"]})
                                     for ds in sorted({p["dataset"] for p in probes.values()})}}
    med_ms = latency_median_by_dataset(probes)
    result["latency_median_ms_by_dataset"] = med_ms
    if probes and split == "train":  # không case nào chạy được: không xếp hạng / chọn trên kết quả rỗng
        rows = rank_train(rows)
        result["top3"] = top_configs(rows)
        result["top3_effective_min_delta_ms"] = [_effective_by_dataset(c, med_ms) for c in result["top3"]]
        result["fp_ok_any"] = any(_fp_ok(r) for r in rows)
    elif probes:
        result["selected"] = select_dev(rows) if rows else None
        if result["selected"]:
            result["selected"]["effective_min_delta_ms"] = _effective_by_dataset(result["selected"]["params"], med_ms)
    result["configs"] = rows
    out.mkdir(parents=True, exist_ok=True)
    path = _unique(out, f"anomaly-fit-{split}-{stamp}")
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return path


def _row(split: str, cfg: dict, name: str, a: dict, git: str) -> str:
    p = cfg["params"]
    return (f"| {split} | {p['z_threshold']:g} | {p['consecutive']} | {_rel(p):g} | {_lmd_eff(p):g} | {name} | {a['n']} | {_fmt(a['fp_per_hour'])} | "
            f"{_fmt(a['normal_hours'], 2)} | {_fmt(a['detection_rate'])} | {_fmt(a['latency_median_s'], 0)} | "
            f"{_fmt(a['root_alarm_rate'])} | {git} |")


def _cfg_str(p: dict) -> str:
    return (f"z = {p['z_threshold']:g}, k = {p['consecutive']}, rel_floor = {_rel(p):g}, "
            f"latency_min_delta = {_lmd_eff(p):g}")


def _ms_str(by_ds: dict[str, float | None], prefix: str = "") -> str:
    return ", ".join(f"{ds} {prefix}{_fmt(v, 1)} ms" for ds, v in by_ds.items()) or "—"


def render_table(results: dict[str, dict]) -> str:
    lines = [
        "## Detector bất thường: fit offline Train → Dev (G4-01)",
        "",
        "> Sinh bởi `eval/bench/anomaly_fit.py`. Robust z-score median/MAD trên chuỗi resample 30 s; offline baseline = "
        "mọi dữ liệu trước điểm đánh giá (live: 45 phút). Lưới z ∈ {4, 6, 8, 10} × k ∈ {2, 3, 4} × rel_floor ∈ "
        "{0, 0.5, 1, 2} (sàn tương đối của latency) × latency_min_delta ∈ {0.05, 0.1, 0.2} s; horizon 5 phút.",
        f"> {LIVE_NOTE}",
        f"> {FP_NOTE}",
        "> Phát hiện = báo động trên service không báo trước inject; latency = báo động đầu như thế − inject.",
        "",
        "| Split | z | k | rel_floor | latency_min_delta (s) | Bộ | n | FP/giờ | giờ bình thường | detection "
        "| latency median (s) | root báo | git |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for split in ("train", "dev"):
        r = results.get(split)
        if not r:
            continue
        for cfg in r["configs"]:
            lines.append(_row(split, cfg, "gộp", cfg, r["git"]))
            for name, a in cfg.get("by_dataset", {}).items():
                lines.append(_row(split, cfg, name, a, r["git"]))
            for name, a in cfg.get("by_signal", {}).items():
                lines.append(_row(split, cfg, f"tín hiệu {name}", a, r["git"]))
    tr, dv = results.get("train"), results.get("dev")
    lines.append("")
    for split, r in (("train", tr), ("dev", dv)):
        if r and r.get("latency_median_ms_by_dataset"):
            lines.append(f"- Median latency theo bộ ({split}): {_ms_str(r['latency_median_ms_by_dataset'])}")
    if tr:
        lines.append(f"- Top {TOP_N} Train → Dev: " + "; ".join(
            _cfg_str(c) for c in tr.get("top3", [])))
        for c, eff in zip(tr.get("top3", []), tr.get("top3_effective_min_delta_ms", []), strict=False):
            lines.append(f"  - Ngưỡng chênh hiệu lực ({EFF_NOTE}) của {_cfg_str(c)}: {_ms_str(eff, '≥ ')}")
        if not tr.get("fp_ok_any", True):
            lines.append(f"- Rủi ro: không cấu hình nào FP/giờ ≤ {FP_PER_HOUR_MAX} trên Train.")
    if dv and dv.get("selected"):
        s = dv["selected"]
        lines.append(f"- Chọn trên Dev: {_cfg_str(s['params'])}"
                     + (f". Rủi ro: {s['risk']}." if s.get("risk") else "."))
        if s.get("effective_min_delta_ms"):
            lines.append(f"  - Ngưỡng chênh hiệu lực ({EFF_NOTE}): {_ms_str(s['effective_min_delta_ms'], '≥ ')}")
    return "\n".join(lines)


def update_report(report: Path, table: str) -> None:
    """Thay khối giữa START / END (không có thì nối cuối file); phần ngoài mốc giữ nguyên từng byte."""
    text = report.read_text(encoding="utf-8") if report.exists() else ""
    block = f"{START}\n{table}\n{END}"
    n_start, n_end = text.count(START), text.count(END)
    if n_start == n_end == 0:
        text = text.rstrip("\n") + "\n\n" + block + "\n"
    elif n_start == n_end == 1 and text.index(START) < text.index(END):
        i, j = text.index(START), text.index(END) + len(END)
        text = text[:i] + block + text[j:]
    else:
        raise ValueError(f"{report}: mốc {START} / {END} hỏng (cần đúng một cặp, START trước END); sửa tay rồi chạy lại")
    report.write_text(text, encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--split", required=True, choices=splits.SPLIT_NAMES)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--configs", type=Path, help="file kết quả Train (.json, lấy top3) hoặc list cấu hình")
    ap.add_argument("--splits", type=Path, default=splits.SPLITS)
    ap.add_argument("--answers", type=Path, default=splits.ANSWERS)
    ap.add_argument("--blind", type=Path, default=splits.BLIND)
    ap.add_argument("--out", type=Path, default=RESULTS)
    ap.add_argument("--report", type=Path, default=REPORT)
    ap.add_argument("--grid-z", type=parse_grid_z, default=GRID_Z,
                    help="các z của lưới Train, cách nhau dấu phẩy (mặc định 4,6,8,10)")
    args = ap.parse_args(argv)
    t0 = time.monotonic()
    if args.split in HELD_OUT:
        print(f"Tập {args.split} giữ kín: không fit tham số trên đó (chỉ train / dev).", file=sys.stderr)
        raise SystemExit(2)
    if args.configs:
        configs = load_configs(args.configs)
    elif args.split == "dev":
        train = latest_results(args.out).get("train")
        if not train:
            ap.error("dev cần --configs hoặc một lần chạy Train đủ split trong --out")
        configs = [dict(c) for c in train["top3"]]
    else:
        configs = grid(args.grid_z)
    ids = splits.load_split(args.split, args.splits)
    answers = splits.load_answers(args.answers, ids)
    path = run(args.split, configs, answers=answers, blind=args.blind, out=args.out, limit=args.limit)
    result = json.loads(path.read_text(encoding="utf-8"))
    if not result["probe"]:
        print(f"LỖI: không case nào chạy được ({len(result['errors'])}/{result['n_cases']} case lỗi, xem `errors` "
              f"trong {path.name}); không ghi top3 / không cập nhật report.", file=sys.stderr)
        return 1
    if result["errors"]:
        print(f"CẢNH BÁO: {len(result['errors'])}/{result['n_cases']} case lỗi (không tính), xem `errors` trong "
              f"{path.name}", file=sys.stderr)
    print(f"tín hiệu theo bộ: {result['signals_by_dataset']}")
    for cfg in result["configs"]:
        print(f"{_cfg_str(cfg['params'])}: "
              f"FP/giờ {_fmt(cfg['fp_per_hour'])}, detection {_fmt(cfg['detection_rate'])}, "
              f"latency median {_fmt(cfg['latency_median_s'], 0)} s, root báo {_fmt(cfg['root_alarm_rate'])}")
    print(f"Median latency theo bộ: {_ms_str(result['latency_median_ms_by_dataset'])}")
    if args.split == "train":
        print(f"top {TOP_N}: {result['top3']}")
        for c, eff in zip(result["top3"], result["top3_effective_min_delta_ms"], strict=True):
            print(f"  ngưỡng chênh hiệu lực ({EFF_NOTE}) của {_cfg_str(c)}: {_ms_str(eff, '≥ ')}")
    else:
        print(f"chọn: {result['selected']}")
        if result["selected"]:
            print(f"  ngưỡng chênh hiệu lực ({EFF_NOTE}): "
                  f"{_ms_str(result['selected']['effective_min_delta_ms'], '≥ ')}")
    if args.limit is None:
        update_report(args.report, render_table(latest_results(args.out)))
    print(f"kết quả: {path}")
    print(f"thời gian chạy: {time.monotonic() - t0:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
