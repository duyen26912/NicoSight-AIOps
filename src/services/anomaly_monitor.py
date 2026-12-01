"""Vòng detector bất thường nền (G4-01): golden signals live → robust z → alert `source="anomaly"`.

Mỗi `interval` giây: lấy golden signals của mọi service từ `LiveDataSource`, resample về bước `interval`
(Prometheus live trả bước 15 s), chạy `evidence.anomaly.scan`, rồi đưa kết quả vào `IncidentService.ingest`
như mọi nguồn alert khác. Nhờ vậy alert của detector gom chung incident với alert Alertmanager cùng sự cố.

- Cặp (service, tín hiệu) mới bất thường → `ingest(alert, "trigger")`; incident vừa `created` thì tự chẩn đoán
  (`DiagnosisPipeline.on_incident_created`, như `_auto_diagnose` của webhook). Tối đa `max_alerts_per_cycle`
  alert mới mỗi chu kỳ (bão alert), phần dư thử lại ở chu kỳ sau.
- Cặp đang firing và vẫn bất thường: KHÔNG ingest lại (không ghi đè `received_at`, không mở transaction DB và sự
  kiện WebSocket mỗi chu kỳ). Baseline của cặp đó neo ở `first_seen` (đóng băng): sự cố dài hơn baseline vẫn firing.
- Cặp đang firing mà `resolve_cycles` chu kỳ liên tiếp không bất thường → `ingest(..., "resolve")`. Series thiếu /
  cũ ở một chu kỳ không tính là bình thường (giữ nguyên bộ đếm): mất dữ liệu không phải bằng chứng đã hồi phục.
  Khác fit offline (`eval/bench/anomaly_fit.py` kết thúc một đợt ở bucket bình thường đầu tiên): live chờ đủ
  `resolve_cycles` để alert không bật / tắt liên tục quanh ngưỡng.
- Cửa sổ truy vấn kẹp không sớm hơn `end − 3h`. Cặp firing có baseline đóng băng `[first_seen − baseline,
  first_seen)` bắt đầu trước mép cửa sổ (sự cố dài hơn 3h − baseline, hoặc alert nạp lại có `starts_at` cũ) thì
  baseline bị cắt: chu kỳ đó không tính là bằng chứng bình thường (giữ bộ đếm, như series thiếu), cảnh báo một lần
  mỗi cặp. Hệ quả: alert như vậy không tự resolve nữa (baseline luôn bị cắt), chờ người resolve; chấp nhận giữ
  firing hơn là resolve nhầm một sự cố dài.
- Service biến mất hẳn (không còn series nào) thì monitor không báo: thiếu dữ liệu không phải bất thường;
  trường hợp này để rule Prometheus `ServiceTrafficDrop` lo.
- Restart: `restore()` nạp lại alert anomaly đang firing từ `IncidentService` để chu kỳ sau resolve được.
- Lỗi datasource / bất kỳ exception nào trong chu kỳ → log warning, bỏ chu kỳ; thread không chết.

Giả định MỘT process: trạng thái firing nằm trong bộ nhớ của monitor (Dockerfile chạy 1 worker uvicorn, Deployment
backend `replicas: 1`). Nhiều process sẽ cùng ingest trùng. Ingest chạy trong thread `anomaly-monitor`, ngoài event
loop: `IncidentService` có RLock + transaction DB, `events` phát qua `call_soon_threadsafe`.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from src.config import Settings
from src.datasources.base import DataSource, MetricSeries, TimeWindow
from src.evidence import anomaly
from src.evidence.anomaly import AnomalyParams, Detection
from src.models.incident import Alert
from src.services.diagnosis_pipeline import DiagnosisPipeline
from src.services.incident_service import IncidentService, IngestResult

logger = logging.getLogger("itops.anomaly")

SOURCE = "anomaly"
# Tín hiệu của datasource → (alertname, `Alert.signal`). `dedup_key` = "<service>:<Alert.signal>".
SIGNALS: dict[str, tuple[str, str]] = {
    "error_ratio": ("AnomalyErrorRatio", "errors"),
    "latency_p99_seconds": ("AnomalyLatencyP99", "latency"),
    "request_rate": ("AnomalyRequestRate", "traffic"),
}
_ALERT_SIGNAL_TO_METRIC = {sig: metric for metric, (_, sig) in SIGNALS.items()}
# Không phải service của app: tải giả lập, client ngoài, nhãn thiếu.
IGNORED_SERVICES = frozenset({"loadgenerator", "user", "unknown"})
MAX_LOOKBACK = timedelta(hours=3)

Key = tuple[str, str]  # (service, tín hiệu datasource)


@dataclass
class _Firing:
    first_seen: datetime
    normal_cycles: int = 0
    warned_truncated: bool = False


class AnomalyMonitor:
    def __init__(
        self,
        datasource: DataSource,
        incidents: IncidentService,
        pipeline: DiagnosisPipeline,
        settings: Settings,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self._ds = datasource
        self._incidents = incidents
        self._pipeline = pipeline
        self._clock = clock
        self._params = AnomalyParams(
            z_threshold=settings.anomaly_z_threshold,
            consecutive=settings.anomaly_consecutive,
            baseline_minutes=settings.anomaly_baseline_minutes,
            min_failed_per_min=settings.anomaly_min_failed_per_min,
        )
        self._interval = settings.anomaly_interval_seconds
        self._resolve_cycles = settings.anomaly_resolve_cycles
        self._max_alerts = settings.anomaly_max_alerts_per_cycle
        self._firing: dict[Key, _Firing] = {}
        # Cộng dồn `scan(stats=...)`: failed_floor_dropped / failed_floor_no_rate (sàn request lỗi của error_ratio)
        self.floor_stats: dict[str, int] = {}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ---------------- trạng thái ----------------
    def restore(self) -> int:
        """Nạp alert anomaly đang firing (sau restart) vào trạng thái firing, `first_seen = starts_at`."""
        n = 0
        for a in self._incidents.list_alerts():
            if a.source != SOURCE or a.status != "firing":
                continue
            key = _key_of(a)
            if key is None:
                logger.warning("Bỏ qua alert anomaly không đọc được khóa: %s", a.dedup_key)
                continue
            self._firing.setdefault(key, _Firing(first_seen=a.starts_at))
            n += 1
        return n

    # ---------------- một chu kỳ ----------------
    def run_cycle(self) -> list[IngestResult]:
        """Một lượt quét. Lỗi bất kỳ → log warning, trả `[]` (trạng thái firing giữ nguyên)."""
        try:
            return self._cycle()
        except Exception as e:
            logger.warning("Chu kỳ detector bất thường lỗi, bỏ qua: %s", e)
            return []

    def _cycle(self) -> list[IngestResult]:
        end = self._clock()
        step = timedelta(seconds=self._interval)
        baseline = timedelta(minutes=self._params.baseline_minutes)
        start = end - baseline - self._params.consecutive * step
        if self._firing:
            start = min(start, min(f.first_seen for f in self._firing.values()) - baseline)
        start = max(start, end - MAX_LOOKBACK)

        series = self._ds.metrics(TimeWindow(start, end))
        fresh_after = end - 2 * step
        evaluated: list[MetricSeries] = []
        for s in series:
            if s.service in IGNORED_SERVICES or s.signal not in SIGNALS or not s.samples:
                continue
            if max(x.ts for x in s.samples) < fresh_after:  # series cũ (target mất / scrape dừng)
                continue
            evaluated.append(anomaly.resample(s, self._interval))
        seen = {(s.service, s.signal) for s in evaluated}
        truncated = {k for k, f in self._firing.items() if f.first_seen - baseline < start}

        ends = {k: f.first_seen for k, f in self._firing.items()}
        stats: dict[str, int] = {}
        detections = anomaly.scan(evaluated, self._params, baseline_end=ends, stats=stats)
        for k, v in stats.items():
            self.floor_stats[k] = self.floor_stats.get(k, 0) + v
        if stats.get("failed_floor_no_rate"):
            logger.info("Detector bất thường: sàn request lỗi không áp được cho %d detection (thiếu request_rate)",
                        stats["failed_floor_no_rate"])
        abnormal = {(d.service, d.signal) for d in detections}

        results: list[IngestResult] = []
        new = [d for d in detections if (d.service, d.signal) not in self._firing]
        for d in new[: self._max_alerts]:
            res = self._incidents.ingest(self._alert(d, end), "trigger")
            self._firing[(d.service, d.signal)] = _Firing(first_seen=d.first_seen)
            results.append(res)
            self._auto_diagnose(res)
        if len(new) > self._max_alerts:
            logger.warning(
                "Detector bất thường: %d cặp mới, chỉ mở %d alert chu kỳ này: %s",
                len(new),
                self._max_alerts,
                ", ".join(f"{d.service}:{d.signal}" for d in new[self._max_alerts :]),
            )

        for key, f in list(self._firing.items()):
            if key in abnormal:
                f.normal_cycles = 0
                continue
            if key not in seen:  # không có dữ liệu chu kỳ này: không tính là bình thường
                continue
            if key in truncated:  # baseline đóng băng bị kẹp 3h cắt: không đủ căn cứ để nói đã hồi phục
                if not f.warned_truncated:
                    f.warned_truncated = True
                    logger.warning(
                        "Detector bất thường: %s:%s firing từ %s, baseline đóng băng nằm ngoài cửa sổ %s phút; "
                        "giữ firing, không tự resolve",
                        key[0], key[1], f.first_seen.isoformat(), int(MAX_LOOKBACK.total_seconds() // 60),
                    )
                continue
            f.normal_cycles += 1
            if f.normal_cycles >= self._resolve_cycles:
                results.append(self._incidents.ingest(self._resolved_alert(key, end), "resolve"))
                del self._firing[key]
        return results

    def _auto_diagnose(self, res: IngestResult) -> None:
        if res.outcome != "created" or res.incident is None:
            return
        try:
            self._pipeline.on_incident_created(res.incident.id)
        except Exception:  # chẩn đoán lỗi không được làm mất alert đã ghi nhận
            logger.exception("Không khởi động được chẩn đoán cho %s", res.incident.id)

    @staticmethod
    def _alert(d: Detection, now: datetime) -> Alert:
        name, signal = SIGNALS[d.signal]
        return Alert(
            source=SOURCE,
            dedup_key=f"{d.service}:{signal}",
            service=d.service,
            name=name,
            severity="warning",
            signal=signal,
            summary=f"{d.signal} {d.value:.4g} (median {d.baseline_median:.4g}, z={d.z:.1f})",
            starts_at=d.first_seen,
            received_at=now,
            labels={"detector": "robust_z", "z": f"{d.z:.1f}", "direction": d.direction},
        )

    @staticmethod
    def _resolved_alert(key: Key, now: datetime) -> Alert:
        service, metric = key
        name, signal = SIGNALS[metric]
        return Alert(
            source=SOURCE,
            dedup_key=f"{service}:{signal}",
            service=service,
            name=name,
            signal=signal,
            status="resolved",
            ends_at=now,
            received_at=now,
        )

    # ---------------- thread ----------------
    def start(self) -> None:
        """`restore()` rồi mở thread daemon `anomaly-monitor`; chu kỳ đầu chạy ngay."""
        try:
            n = self.restore()
            if n:
                logger.info("Detector bất thường: nạp lại %d alert đang firing", n)
        except Exception:
            logger.exception("Không nạp lại được alert anomaly đang firing")
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="anomaly-monitor", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self.run_cycle()
            self._stop.wait(self._interval)

    def stop(self, timeout: float = 5) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout)


def _key_of(alert: Alert) -> Key | None:
    service, signal = alert.service, alert.signal
    if not service or not signal:
        service, _, signal = alert.dedup_key.rpartition(":")
    metric = _ALERT_SIGNAL_TO_METRIC.get(signal or "")
    return (service, metric) if service and metric else None


def maybe_start_monitor(settings: Settings) -> AnomalyMonitor | None:
    """Mở monitor khi `ANOMALY_ENABLED=true` và `DATASOURCE_MODE=live`; không thì None (in lý do)."""
    if not settings.anomaly_enabled:
        print("Anomaly detector: off (ANOMALY_ENABLED=false)")
        return None
    if settings.datasource_mode != "live":
        print(f"Anomaly detector: off (cần DATASOURCE_MODE=live, đang là {settings.datasource_mode})")
        return None
    # Singleton như webhook alert dùng; datasource live dùng chung httpx.Client với pipeline chẩn đoán.
    from src.services.diagnosis_pipeline import _live_datasource, get_diagnosis_pipeline
    from src.services.incident_service import get_incident_service

    monitor = AnomalyMonitor(_live_datasource(), get_incident_service(), get_diagnosis_pipeline(), settings)
    monitor.start()
    print(
        f"Anomaly detector: on (mỗi {settings.anomaly_interval_seconds}s, z≥{settings.anomaly_z_threshold:g}, "
        f"k={settings.anomaly_consecutive}, sàn {settings.anomaly_min_failed_per_min:g} request lỗi/phút, "
        f"baseline {settings.anomaly_baseline_minutes} phút)"
    )
    return monitor
