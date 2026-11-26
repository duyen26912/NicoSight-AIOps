"""G4-11: gợi ý loại lỗi thống kê (`src/evidence/fault_hint.py`).

Độ mạnh của nhóm = `log(tỉ lệ)` lớn nhất của các tín hiệu tăng đạt `raised()`; luật theo thứ tự disk → socket →
mem → cpu → net (delay). Chuỗi giả, không đọc case thật.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

from src.datasources.base import MetricSeries, Sample
from src.evidence.deviation import Deviation, deviations, level, raised
from src.evidence.fault_hint import (
    DEFAULT,
    SIGNAL_GROUP,
    HintParams,
    fault_hint,
    group_strengths,
    hint_evidence,
)
from src.evidence.ledger import EvidenceLedger

T0 = datetime(2026, 11, 18, 9, 0, tzinfo=UTC)
CUT = T0 + timedelta(seconds=300)
P = HintParams(mem_over_cpu=0.3, disk_min=0.7, socket_min=0.7)
L = math.log


def _ms(signal: str, base: float, factor: float, svc: str = "svc", jitter: float = 0.01) -> MetricSeries:
    """10 điểm nền (bước 30 s, có nhiễu nhỏ để IQR > 0) rồi 5 điểm = nền × factor từ CUT."""
    start = CUT - timedelta(seconds=300)
    samples = [Sample(start + timedelta(seconds=30 * i), base * (1 + jitter * ((i % 3) - 1))) for i in range(10)]
    samples += [Sample(CUT + timedelta(seconds=30 * i), base * factor) for i in range(5)]
    return MetricSeries(svc, signal, samples)


# ---------------- fault_hint (luật trên độ mạnh nhóm) ----------------
def test_mem_wins_when_cpu_follows():
    # memory leak kéo CPU lên mạnh hơn: mem ≥ 0.3 × cpu → mem
    assert fault_hint({"mem": L(2.0), "cpu": L(6.0)}, P)[0] == "mem"


def test_cpu_alone():
    assert fault_hint({"cpu": L(4.0)}, P)[0] == "cpu"
    # mem quá nhỏ so với cpu → cpu
    assert fault_hint({"cpu": L(20.0), "mem": L(1.1)}, P)[0] == "cpu"


def test_disk_before_cpu():
    assert fault_hint({"disk": L(3.0), "cpu": L(2.5)}, P)[0] == "disk"
    # disk dưới ngưỡng (×1.5 < ×2) → không lấn cpu
    assert fault_hint({"disk": L(1.5), "cpu": L(1.2)}, P)[0] == "cpu"
    # disk nhỏ hơn cpu → cpu
    assert fault_hint({"disk": L(3.0), "cpu": L(5.0)}, P)[0] == "cpu"


def test_socket_before_cpu():
    assert fault_hint({"socket": L(3.0), "cpu": L(2.0)}, P)[0] == "socket"
    assert fault_hint({"socket": L(1.3)}, P)[0] is None  # dưới socket_min, không nhóm nào khác


def test_latency_only_is_delay():
    fault, reason = fault_hint({"net": L(12.0)}, P)
    assert fault == "delay" and "net ×12" in reason


def test_nothing_is_none():
    fault, reason = fault_hint({}, P)
    assert fault is None and reason


def test_reason_lists_factors_strongest_first():
    _, reason = fault_hint({"cpu": L(1.4), "mem": L(2.1)}, P)
    assert reason == "mem ×2.1, cpu ×1.4"


def test_argmax_mode():
    a = HintParams(mem_over_cpu=0.3, disk_min=0.7, socket_min=0.7, argmax=True)
    assert fault_hint({"mem": L(2.0), "cpu": L(6.0)}, a)[0] == "cpu"
    assert fault_hint({"net": L(6.0), "cpu": L(2.0)}, a)[0] == "delay"
    assert fault_hint({}, a)[0] is None


def test_default_is_rule_mode():
    assert DEFAULT.argmax is False


# ---------------- group_strengths (chuỗi → độ mạnh nhóm) ----------------
def test_group_strengths_from_series():
    s = group_strengths([_ms("memory_bytes", 1e8, 2.0), _ms("cpu", 2.0, 4.0), _ms("latency_p99_seconds", 0.02, 1.0),
                         _ms("workload", 10.0, 5.0)], CUT)
    assert set(s) == {"svc"}
    assert set(s["svc"]) == {"mem", "cpu"}  # latency không đổi, workload không thuộc nhóm nào
    assert abs(s["svc"]["cpu"] - L(4.0)) < 0.02 and abs(s["svc"]["mem"] - L(2.0)) < 0.02


def test_decrease_never_counts():
    assert group_strengths([_ms("cpu", 2.0, 0.2)], CUT) == {}


def test_live_signal_names():
    s = group_strengths([_ms("cpu_throttle_ratio", 0.05, 9.0, jitter=0.0)], CUT)
    assert set(s["svc"]) == {"cpu"}
    assert fault_hint(s["svc"], P)[0] == "cpu"  # không có diskio / socket: không lỗi
    assert {"cpu_cores", "memory_limit_ratio", "error_ratio"} <= set(SIGNAL_GROUP)


def test_flat_zero_baseline_not_disk():
    # diskio nền 0 cả đoạn, sau alert 0.002: z khổng lồ do sàn thang, không có tỉ lệ → không phải disk
    disk = _ms("diskio", 0.0, 1.0)
    disk = MetricSeries("svc", "diskio", [Sample(x.ts, 0.0 if x.ts < CUT else 0.002) for x in disk.samples])
    s = group_strengths([disk, _ms("cpu", 2.0, 3.0)], CUT)
    assert set(s["svc"]) == {"cpu"}
    assert fault_hint(s["svc"], P)[0] == "cpu"


def test_zero_baseline_real_disk_counts_as_x3():
    disk = _ms("diskio", 0.0, 1.0)
    disk = MetricSeries("svc", "diskio", [Sample(x.ts, 0.0 if x.ts < CUT else 2e5) for x in disk.samples])
    s = group_strengths([disk], CUT)
    assert s["svc"] == {"disk": L(3.0)}


def test_raised_matches_level_and_zero_base_guard():
    assert raised(Deviation("s", "cpu", 20.0, 3.0), 6.0)
    assert not raised(Deviation("s", "cpu", 2.0, 3.0), 6.0)
    assert not raised(Deviation("s", "diskio", 99.0, None), 0.01)
    assert raised(Deviation("s", "diskio", 99.0, None), 2e5)
    assert not raised(Deviation("s", "socket", 99.0, None), 2e5)  # không có ngưỡng nền 0
    assert level(Deviation("s", "socket", 99.0, None)) >= 1


# ---------------- hint_evidence (dòng ledger) ----------------
def test_hint_evidence_line_per_service():
    ledger = EvidenceLedger()
    series = [_ms("cpu", 2.0, 4.0), _ms("cpu", 2.0, 1.0, svc="b")]
    hint_evidence(series, {"svc": CUT, "b": CUT, "nodata": CUT}, ledger, P)
    items = ledger.all()
    assert [e.service for e in items] == ["b", "svc"]  # sắp theo tên; nodata không có chuỗi → không dòng
    b, svc = items
    assert b.source == "metrics" and b.ref["tool"] == "fault_hint" and b.ref["fault"] is None
    assert b.text.startswith("Gợi ý thống kê loại lỗi cho b: không rõ (")
    assert svc.ref["fault"] == "cpu" and svc.ref["strengths"] == {"cpu": round(L(4.0), 3)}
    assert svc.text == ("Gợi ý thống kê loại lỗi cho svc: cpu (cpu ×4) — chỉ là gợi ý, kiểm với bằng chứng khác")


def test_hint_uses_alert_time():
    # Cùng mốc alert_time thì độ mạnh nhóm = log(tỉ lệ) của deviations(series, alert_time) (cách đo của thẻ Train).
    series = [_ms("memory_bytes", 1e8, 2.5), _ms("cpu", 2.0, 4.0), _ms("diskio", 5e4, 1.5)]
    ledger = EvidenceLedger()
    hint_evidence(series, {"svc": CUT}, ledger, P)
    (e,) = ledger.all()
    expected: dict[str, float] = {}
    for d in deviations(series, CUT):
        if d.z > 0 and level(d) >= 1:
            g = SIGNAL_GROUP[d.signal]
            expected[g] = max(expected.get(g, 0.0), round(math.log(d.ratio), 3))
    assert e.ref["strengths"] == expected and set(expected) == {"mem", "cpu", "disk"}
    # mốc sớm hơn (đoạn sau mốc lẫn cả nền) → tỉ lệ nhỏ hơn: đúng là đang dùng mốc truyền vào
    other = EvidenceLedger()
    hint_evidence(series, {"svc": CUT - timedelta(seconds=150)}, other, P)
    assert other.all()[0].ref["strengths"] != expected
