"""G4-11: tín hiệu tài nguyên của replay (`cpu`, `diskio`, `socket`, `workload`) vào evidence.

Trước G4-11, `_series_evidence` chỉ biết tên tín hiệu live (`cpu_cores`, …) nên mọi tín hiệu tài nguyên của
RCAEval trừ `memory_bytes` bị bỏ qua: ledger của service gốc chỉ có latency / lỗi / lưu lượng / memory, agent
không thấy CPU / disk / socket để đoán loại lỗi. Tín hiệu live phải giữ nguyên từng byte.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from src.agents.collect import _series_evidence
from src.datasources.base import MetricSeries, Sample
from src.evidence.ledger import EvidenceLedger

T0 = datetime(2026, 11, 18, 9, 0, tzinfo=UTC)
SPLIT = T0 + timedelta(seconds=300)


def _ms(signal: str, base: list[float], recent: list[float], svc: str = "svc") -> MetricSeries:
    """Nền trước SPLIT (bước 30 s, kết thúc ngay trước SPLIT), gần đây từ SPLIT."""
    start = SPLIT - timedelta(seconds=30 * len(base))
    samples = [Sample(start + timedelta(seconds=30 * i), v) for i, v in enumerate(base)]
    samples += [Sample(SPLIT + timedelta(seconds=30 * i), v) for i, v in enumerate(recent)]
    return MetricSeries(svc, signal, samples)


def _lines(series: list[MetricSeries]) -> EvidenceLedger:
    ledger = EvidenceLedger()
    _series_evidence(series, {"svc": SPLIT}, ledger, "metrics.resources")
    return ledger


def test_replay_cpu_reaches_ledger():
    ledger = _lines([_ms("cpu", [2.0] * 10, [10.0] * 5)])
    items = ledger.all()
    assert len(items) == 1
    e = items[0]
    assert "CPU" in e.text and "[bất thường]" in e.text
    assert e.ref["signal"] == "cpu"
    assert e.text.startswith("svc CPU: nền 2.00 → gần đây 10.00 (×5), hiện tại 10.00, đỉnh 10.00 lúc ")


def test_diskio_zero_baseline_no_crash():
    flat = _lines([_ms("diskio", [0.0] * 10, [0.0] * 5)]).all()
    assert len(flat) == 1 and "[bất thường]" not in flat[0].text and "disk I/O" in flat[0].text
    # Nền 0: không có tỉ lệ, z khổng lồ chỉ do sàn thang 1e-3 → chỉ đánh dấu khi trung bình sau mốc ≥ _ZERO_BASE_MIN.
    small = _lines([_ms("diskio", [0.0] * 10, [50.0] * 5)]).all()
    assert len(small) == 1 and "[bất thường]" not in small[0].text
    assert "×" not in small[0].text  # nền 0 → không có tỉ lệ


def test_zero_baseline_tiny_step_not_tagged():
    tiny = _lines([_ms("diskio", [0.0] * 10, [0.01] * 5)]).all()
    assert len(tiny) == 1 and "[bất thường]" not in tiny[0].text
    sock = _lines([_ms("socket", [0.0] * 10, [1.0] * 5)]).all()  # socket không có ngưỡng nền 0 → không dấu
    assert len(sock) == 1 and "[bất thường]" not in sock[0].text


def test_diskio_zero_baseline_real_stress_tagged():
    items = _lines([_ms("diskio", [0.0] * 10, [2e5] * 5)]).all()
    assert len(items) == 1 and "[bất thường]" in items[0].text and "×" not in items[0].text


def test_socket_flat_not_anomalous():
    # Nền rất phẳng: z bão hòa nhưng lệch tương đối 4% < 10% → không đánh dấu (level 0).
    items = _lines([_ms("socket", [100.0] * 10, [104.0] * 5)]).all()
    assert len(items) == 1 and "[bất thường]" not in items[0].text
    assert items[0].text.startswith("svc socket: nền 100 → gần đây 104 (×1.04)")


def test_workload_label_and_error_dropped():
    items = _lines([
        _ms("workload", [10.0] * 10, [3.0] * 5),
        _ms("error", [0.0] * 10, [9.0] * 5),  # `error` của RCAEval: đã có error_ratio từ trace → bỏ
    ]).all()
    assert [e.ref["signal"] for e in items] == ["workload"]
    assert "lưu lượng (workload)" in items[0].text and "[bất thường]" in items[0].text


def test_raw_signal_short_baseline_written_without_tag():
    # 2–4 điểm nền: đủ cho `_series_evidence` (≥ 2) nhưng chưa đủ MIN_NORMAL để đo độ lệch → ghi dòng, không dấu.
    items = _lines([_ms("cpu", [2.0] * 3, [10.0] * 5)]).all()
    assert len(items) == 1 and "[bất thường]" not in items[0].text and "×" not in items[0].text


_LIVE_EXPECTED = (
    "[m-1] (metrics, svc) svc CPU: nền 0.100 core → gần đây 0.500 core, hiện tại 0.500 core, đỉnh 0.500 core "
    "lúc 09:05:00 [bất thường]\n"
    "[m-2] (metrics, svc) svc CPU bị throttle: nền 1% → gần đây 1%, hiện tại 1%, đỉnh 1% lúc 09:05:00\n"
    "[m-3] (metrics, svc) svc tỉ lệ lỗi: nền 0.1% → gần đây 7.8%, hiện tại 9.0%, đỉnh 10.0% lúc 09:05:30 [bất thường]\n"
    "[m-4] (metrics, svc) svc p99 latency: nền 20ms → gần đây 490ms, hiện tại 500ms, đỉnh 600ms lúc 09:06:30 [bất thường]\n"
    "[m-5] (metrics, svc) svc memory: nền 100MiB → gần đây 140MiB, hiện tại 200MiB, đỉnh 200MiB lúc 09:07:00 [bất thường]\n"
    "[m-6] (metrics, svc) svc memory/limit: nền 50% → gần đây 77%, hiện tại 90%, đỉnh 90% lúc 09:07:00 [bất thường]\n"
    "[m-7] (metrics, svc) svc lưu lượng: nền 5.00 req/s → gần đây 1.04 req/s, hiện tại 1.00 req/s, đỉnh 1.20 req/s "
    "lúc 09:05:30 [bất thường]\n"
    "[m-8] (metrics, svc) svc restart 2 lần trong cửa sổ"
)  # chụp từ code trước G4-11 (3b8d692)


def _base10(v: float) -> list[float]:
    return [v] * 10


def _live_fixture() -> list[MetricSeries]:
    base10 = _base10
    return [
        _ms("latency_p99_seconds", base10(0.02), [0.4, 0.5, 0.45, 0.6, 0.5]),
        _ms("error_ratio", base10(0.001), [0.05, 0.1, 0.08, 0.07, 0.09]),
        _ms("request_rate", base10(5.0), [1.0, 1.2, 0.9, 1.1, 1.0]),
        _ms("cpu_cores", base10(0.1), [0.5] * 5),
        _ms("cpu_throttle_ratio", base10(0.01), [0.01] * 5),
        _ms("memory_bytes", base10(100 * 2**20), [110 * 2**20, 120 * 2**20, 130 * 2**20, 140 * 2**20, 200 * 2**20]),
        _ms("memory_limit_ratio", base10(0.5), [0.6, 0.7, 0.8, 0.85, 0.9]),
        _ms("restarts", base10(0.0), [0.0, 1.0, 1.0, 2.0, 2.0]),
    ]


def test_live_ledger_byte_identical():
    assert _lines(_live_fixture()).render() == _LIVE_EXPECTED
