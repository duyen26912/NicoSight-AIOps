"""BARO (Pham, Ha, Zhang — FSE 2024, DOI 10.1145/3660805), bản thuần Python cho MVP-08.

Hai bước, xác định, không LLM, không I/O:

1. `detect_change_point`: ước lượng t̂_A (mốc chia normal / abnormal) bằng BOCPD
   (Adams & MacKay 2007) đa biến với hiệp phương sai CHÉO (mỗi chiều Normal-Gamma độc lập),
   CHỈ trên tín hiệu Latency + Errors như bài báo. Bài báo dùng Inverse-Wishart đầy đủ
   (30–170 s/case); bản chéo đủ cho MVP và chạy dưới 1 giây.
2. `robust_scores`: RobustScorer — median / IQR học trên đoạn normal [t0, t̂_A), điểm của
   metric là max |x − med| / IQR trên đoạn abnormal [t̂_A, end]. Dùng MỌI metric
   (golden signals + CPU / mem).

Chỗ lệch có chủ đích so với bài báo (edge case bài báo không nói):
- t̂_A lấy là ĐẦU run mới (t − run length MAP) thay vì bước t phát hiện được; với tín hiệu
  có bước nhảy, cách này gần thời điểm lỗi hơn. RobustScorer ít nhạy với t̂_A nên không đổi kết luận.
- Chống spike lẻ (p99 thật từ histogram_quantile): chuỗi phát hiện qua lọc Hampel
  (`_hampel`) trước BOCPD, vì một spike z≈15 xóa sạch xác suất của run dài. Sau đó BOCPD
  chỉ ĐỀ XUẤT ứng viên; ứng viên được
  nhận khi run mới đã kéo dài `CONFIRM` mốc VÀ median sau ứng viên lệch median trước đó
  ≥ `SHIFT_MIN` thang IQR trên ít nhất một chiều. Quy tắc gốc `s_t ≤ s_{t-1}` báo giả liên
  tục trên dữ liệu có spike.
- IQR = 0 (chuỗi hằng lúc bình thường, hay gặp với error_ratio): thay bằng độ lệch chuẩn,
  rồi `|med| · 10%`. Thang chia luôn ≥ sàn theo loại tín hiệu (`_scale_floor`): tỉ lệ (0–1) sàn
  1 điểm phần trăm, để error_ratio 0 → 0.05 không lấn một bước nhảy latency thật.
- `restarts` là bộ đếm (0 → 1 cho điểm khổng lồ): không chấm; bằng chứng restart đi qua `pods()`.
- Cần tối thiểu `MIN_NORMAL` điểm normal; thiếu thì bỏ metric đó.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from statistics import median, pstdev, quantiles

from src.datasources.base import MetricSeries

MIN_NORMAL = 5  # số điểm normal tối thiểu để học median / IQR
SCALE_FLOOR = 1e-3  # sàn của thang chia (đơn vị gốc của tín hiệu)
RATIO_SCALE_FLOOR = 0.01  # sàn cho tín hiệu tỉ lệ 0–1 (error_ratio, *_ratio): 1 điểm phần trăm
UNSCORED_SIGNALS = frozenset({"restarts"})
CONFIRM = 8  # run mới phải kéo dài ngần này mốc (~2 phút ở bước 15 s) mới nhận là change point
HAMPEL_WIDTH = 7  # cửa sổ lọc spike trước BOCPD
HAMPEL_K = 3.0
SHIFT_MIN = 2.5  # ứng viên BOCPD phải dời median ≥ ngần này thang IQR (trên ít nhất một chiều)
VERIFY_BEFORE = 120  # số mốc trước ứng viên dùng làm mốc so sánh
FIRST_AT_THRESHOLD = 3.0  # |x − med| / IQR vượt mức này thì coi là thời điểm bất thường đầu tiên
MAX_POINTS = 600  # gom chuỗi phát hiện về tối đa ngần này mốc để BOCPD nhanh
HAZARD_LAMBDA = 250.0  # độ dài run kỳ vọng (hazard hình học = 1 / λ)
MIN_RUN = 10  # bỏ qua change point trong MIN_RUN điểm đầu (chưa đủ đoạn normal)
MAX_RUNS = 300  # giữ tối đa ngần này run length có xác suất cao nhất
_PRUNE = 1e-8


@dataclass(frozen=True)
class MetricScore:
    """Điểm RobustScorer của một metric (fine-grained root cause là metric có điểm cao nhất)."""

    service: str
    signal: str
    score: float
    first_at: datetime | None


def is_detection_signal(signal: str) -> bool:
    """BARO chỉ phát hiện bất thường trên Latency + Errors (traffic / saturation tăng một mình là bình thường)."""
    s = signal.lower()
    return "latency" in s or "error" in s


# ---------------- thống kê bền vững ----------------
def _scale_floor(signal: str | None) -> float:
    s = (signal or "").lower()
    return RATIO_SCALE_FLOOR if "ratio" in s or "error" in s else SCALE_FLOOR


def _robust_center_scale(values: Sequence[float], floor: float = SCALE_FLOOR) -> tuple[float, float]:
    med = median(values)
    scale = 0.0
    if len(values) >= 2:
        q1, _, q3 = quantiles(values, n=4, method="inclusive")
        scale = q3 - q1
        if scale <= 0:
            scale = pstdev(values)
    if scale <= 0:
        scale = abs(med) * 0.1
    return med, max(scale, floor)


# ---------------- bước 2: RobustScorer ----------------
def robust_scores(series: Iterable[MetricSeries], t_a: datetime) -> list[MetricScore]:
    """Điểm BARO cho từng metric quanh mốc `t_a`. Metric thiếu đoạn normal / abnormal bị bỏ."""
    out: list[MetricScore] = []
    for ms in series:
        if ms.signal in UNSCORED_SIGNALS:
            continue
        samples = sorted(ms.samples, key=lambda s: s.ts)
        normal = [s.value for s in samples if s.ts < t_a]
        abnormal = [s for s in samples if s.ts >= t_a]
        if len(normal) < MIN_NORMAL or not abnormal:
            continue
        med, scale = _robust_center_scale(normal, _scale_floor(ms.signal))
        best, best_at, first_at = 0.0, None, None
        for s in abnormal:
            a = abs(s.value - med) / scale
            if a > best:
                best, best_at = a, s.ts
            if first_at is None and a >= FIRST_AT_THRESHOLD:
                first_at = s.ts
        out.append(MetricScore(ms.service, ms.signal, best, first_at or best_at))
    return out


# ---------------- bước 1: BOCPD ----------------
def _grid(series: Sequence[MetricSeries]) -> tuple[list[datetime], list[list[float]]]:
    """Đưa các chuỗi về chung một lưới thời gian (gộp theo bin, điền tiếp giá trị trước)."""
    stamps = sorted({s.ts for ms in series for s in ms.samples})
    if len(stamps) > MAX_POINTS:
        t0, t1 = stamps[0].timestamp(), stamps[-1].timestamp()
        width = (t1 - t0) / MAX_POINTS
        stamps = [datetime.fromtimestamp(t0 + width * i, stamps[0].tzinfo) for i in range(MAX_POINTS)]
    keys = [t.timestamp() for t in stamps]
    columns: list[list[float]] = []
    for ms in series:
        bins: dict[int, list[float]] = {}
        for s in ms.samples:
            i = max(bisect_right(keys, s.ts.timestamp()) - 1, 0)
            bins.setdefault(i, []).append(s.value)
        if not bins:
            continue
        col, last = [], sum(bins[min(bins)]) / len(bins[min(bins)])
        for i in range(len(keys)):
            if i in bins:
                last = sum(bins[i]) / len(bins[i])
            col.append(last)
        col = _hampel(col)
        med, scale = _robust_center_scale(col)
        columns.append([(v - med) / scale for v in col])
    return stamps, columns


def _hampel(col: list[float], width: int = HAMPEL_WIDTH, k: float = HAMPEL_K) -> list[float]:
    """Bộ lọc Hampel: điểm lệch > k·MAD khỏi trung vị trượt (căn giữa) bị thay bằng trung vị đó.

    Chỉ sửa outlier lẻ (spike p99), giữ nguyên các điểm khác: nhiễu vẫn độc lập (BOCPD giả
    định vậy) và mép bước nhảy không dịch (cửa sổ căn giữa qua mép vẫn đa số đúng phía).
    """
    h = width // 2
    out = list(col)
    for i in range(len(col)):
        win = col[max(i - h, 0) : i + h + 1]
        med = median(win)
        mad = 1.4826 * median(abs(v - med) for v in win)
        if mad > 0 and abs(col[i] - med) > k * mad:
            out[i] = med
    return out


def _level_shift(columns: list[list[float]], start: int, end: int) -> bool:
    """Có chiều nào mà median đoạn [start, end] lệch median trước đó ≥ SHIFT_MIN thang IQR không.

    Spike lẻ không dời median → bị loại; bước nhảy / dốc thật thì dời.
    """
    for col in columns:
        before = col[max(start - VERIFY_BEFORE, 0) : start]
        med, scale = _robust_center_scale(before)
        if abs(median(col[start : end + 1]) - med) / scale >= SHIFT_MIN:
            return True
    return False


def _student_t_logpdf(x: float, mu: float, kappa: float, alpha: float, beta: float) -> float:
    df = 2.0 * alpha
    scale2 = beta * (kappa + 1.0) / (alpha * kappa)
    return (
        math.lgamma((df + 1.0) / 2.0)
        - math.lgamma(df / 2.0)
        - 0.5 * math.log(math.pi * df * scale2)
        - (df + 1.0) / 2.0 * math.log1p((x - mu) ** 2 / (df * scale2))
    )


def _logsumexp(xs: Iterable[float]) -> float:
    xs = list(xs)
    m = max(xs)
    return m + math.log(sum(math.exp(x - m) for x in xs))


def _first_change(columns: list[list[float]], n: int) -> int | None:
    """Chỉ số đầu run mới tại change point đầu tiên, hoặc None. BOCPD, hiệp phương sai chéo."""
    d = len(columns)
    log_h, log_1h = math.log(1.0 / HAZARD_LAMBDA), math.log(1.0 - 1.0 / HAZARD_LAMBDA)
    prior = (0.0, 1.0, 1.0, 1.0)  # mu0, kappa0, alpha0, beta0 (dữ liệu đã chuẩn hóa)
    # mỗi run: (log xác suất, run length, [tham số theo chiều])
    runs: list[tuple[float, int, list[tuple[float, float, float, float]]]] = [(0.0, 0, [prior] * d)]
    for t in range(n):
        x = [col[t] for col in columns]
        grown, cp_terms = [], []
        for logp, r, params in runs:
            pred = sum(_student_t_logpdf(x[j], *params[j]) for j in range(d))
            new_params = []
            for j, (mu, kappa, alpha, beta) in enumerate(params):
                dx = x[j] - mu
                new_params.append(
                    (
                        (kappa * mu + x[j]) / (kappa + 1.0),
                        kappa + 1.0,
                        alpha + 0.5,
                        beta + kappa * dx * dx / (2.0 * (kappa + 1.0)),
                    )
                )
            grown.append((logp + pred + log_1h, r + 1, new_params))
            cp_terms.append(logp + pred + log_h)
        runs = [(_logsumexp(cp_terms), 0, [prior] * d), *grown]
        z = _logsumexp(lp for lp, _, _ in runs)
        runs = [(lp - z, r, p) for lp, r, p in runs if lp - z > math.log(_PRUNE)]
        if len(runs) > MAX_RUNS:
            runs = sorted(runs, key=lambda x: -x[0])[:MAX_RUNS]
        map_r = max(runs, key=lambda x: x[0])[1]
        # run MAP bắt đầu sau MIN_RUN điểm normal, đã kéo dài CONFIRM mốc và dời mức tín hiệu thật
        start = t - map_r + 1
        if start >= MIN_RUN and map_r >= CONFIRM and _level_shift(columns, start, t):
            return start
    return None


def detect_change_point(series: Iterable[MetricSeries]) -> datetime | None:
    """t̂_A: change point đầu tiên trên Latency + Errors, hoặc None nếu không thấy bất thường."""
    det = [ms for ms in series if is_detection_signal(ms.signal) and ms.samples]
    if not det:
        return None
    stamps, columns = _grid(det)
    columns = [c for c in columns if any(abs(v) > 0 for v in c)]
    if not columns or len(stamps) <= MIN_RUN:
        return None
    i = _first_change(columns, len(stamps))
    return stamps[i] if i is not None and i < len(stamps) else None
