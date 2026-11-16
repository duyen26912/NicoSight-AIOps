"""FakeDataSource: một case giả lập "paymentservice bị memory leak" (US02-S0).

Dùng chung cho test của ranking (S2), agent (S3), verifier (S5), API (S6) trong lúc
chưa có dữ liệu RCAEval/k3s. Đúng Protocol `DataSource`, dữ liệu xác định.

Kịch bản (30 phút, bước 30 giây):
- phút 0–14: mọi service bình thường;
- từ phút 15: paymentservice latency tăng mạnh + lỗi; log OOMKilled;
- từ phút 16: checkoutservice (gọi payment) chậm theo; từ phút 17: frontend chậm nhẹ.
- productcatalogservice, currencyservice: nhiễu nhẹ, không bất thường.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from src.datasources.base import (
    EdgeSample,
    LogLine,
    MetricSeries,
    Sample,
    TimeWindow,
    TraceSummary,
)

T0 = datetime(2026, 12, 1, 1, 37, tzinfo=UTC)
STEP = timedelta(seconds=30)
N_STEPS = 60
FAULT_AT = T0 + timedelta(minutes=15)

ROOT_CAUSE = "paymentservice"
FAULT_TYPE = "mem"
EXPECTED_PATH = ["paymentservice", "checkoutservice", "frontend"]

EDGES = [
    ("user", "frontend"),
    ("frontend", "checkoutservice"),
    ("frontend", "productcatalogservice"),
    ("frontend", "currencyservice"),
    ("checkoutservice", "paymentservice"),
    ("checkoutservice", "currencyservice"),
    ("checkoutservice", "productcatalogservice"),
    ("user", "paymentservice"),  # cạnh giả do mất trace context — topology.py phải bỏ
]

# service → (phút bắt đầu bất thường, hệ số latency, error ratio khi bất thường)
_PROFILE = {
    "paymentservice": (15, 20.0, 0.30),
    "checkoutservice": (16, 6.0, 0.10),
    "frontend": (17, 2.5, 0.05),
    "productcatalogservice": (None, 1.0, 0.0),
    "currencyservice": (None, 1.0, 0.0),
}


class FakeDataSource:
    name = "fake"

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []  # để test kiểm tra agent đã gọi gì

    def window(self) -> TimeWindow:
        return TimeWindow(T0, T0 + STEP * N_STEPS)

    def metrics(self, window: TimeWindow, services: list[str] | None = None) -> list[MetricSeries]:
        self.calls.append(("metrics", (window, tuple(services or ()))))
        out: list[MetricSeries] = []
        for svc, (start_min, lat_factor, err) in _PROFILE.items():
            if services and svc not in services:
                continue
            lat, errs, rate = [], [], []
            for i in range(N_STEPS):
                ts = T0 + STEP * i
                if not (window.start <= ts <= window.end):
                    continue
                bad = start_min is not None and ts >= T0 + timedelta(minutes=start_min)
                wiggle = 1.0 + 0.02 * ((i * 7) % 5 - 2)  # nhiễu xác định ±4%
                lat.append(Sample(ts, 0.05 * wiggle * (lat_factor if bad else 1.0)))
                errs.append(Sample(ts, err if bad else 0.001))
                rate.append(Sample(ts, 10.0 * wiggle))
            out += [
                MetricSeries(svc, "latency_p99_seconds", lat),
                MetricSeries(svc, "error_ratio", errs),
                MetricSeries(svc, "request_rate", rate),
            ]
        return out

    def topology(self, window: TimeWindow) -> list[EdgeSample]:
        self.calls.append(("topology", (window,)))
        return [EdgeSample(c, s, requests=100.0) for c, s in EDGES]

    def logs(self, service: str, window: TimeWindow, limit: int = 200) -> list[LogLine]:
        self.calls.append(("logs", (service, window, limit)))
        if service == "paymentservice":
            lines = [
                LogLine(service, "paymentservice-7d9f-abc", "FATAL JavaScript heap out of memory", previous=True),
                LogLine(service, "paymentservice-7d9f-abc", "container paymentservice OOMKilled (restart 3)"),
            ]
        elif service == "checkoutservice":
            lines = [LogLine(service, "checkoutservice-5c4b-xyz", "failed to charge card: context deadline exceeded")]
        else:
            lines = [LogLine(service, f"{service}-pod", "request served")]
        return lines[:limit]

    def traces(self, service: str, window: TimeWindow, limit: int = 20) -> list[TraceSummary]:
        self.calls.append(("traces", (service, window, limit)))
        if service in ("paymentservice", "checkoutservice"):
            return [
                TraceSummary("trace-1", "checkoutservice", "hipstershop.PaymentService/Charge", FAULT_AT, 2100.0, True),
            ][:limit]
        return []
