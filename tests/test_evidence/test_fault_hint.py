"""G4-11: gợi ý loại lỗi thống kê (`src/evidence/fault_hint.py`).

Độ mạnh của nhóm = `log(tỉ lệ)` lớn nhất của các tín hiệu tăng đạt `raised()`; luật theo thứ tự disk → socket →
latency trội (delay, chỉ replay) → mem → cpu → net (delay); luật bổ sung 06/12 (chỉ replay) ở cuối file. Chuỗi giả,
không đọc case thật.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

from src.datasources.base import MetricSeries, Sample
from src.evidence.deviation import Deviation, deviations, level, raised
from src.evidence.fault_hint import (
    DEFAULT,
    HINT_V2,
    SIGNAL_GROUP,
    HintParams,
    fault_hint,
    group_strengths,
    hint_evidence,
    shape_features,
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
    # disk đạt ngưỡng thì thắng cả khi cpu mạnh hơn (stress đĩa tự kéo CPU lên)
    assert fault_hint({"disk": L(3.0), "cpu": L(50.0)}, P)[0] == "disk"


def test_socket_before_cpu():
    assert fault_hint({"socket": L(3.0), "cpu": L(2.0)}, P)[0] == "socket"
    assert fault_hint({"socket": L(1.3)}, P)[0] is None  # dưới socket_min, không nhóm nào khác
    # socket đạt ngưỡng thì thắng cả khi cpu mạnh hơn; dưới ngưỡng thì cpu
    assert fault_hint({"socket": L(2.5), "cpu": L(100.0)}, P)[0] == "socket"
    assert fault_hint({"socket": L(1.5), "cpu": L(100.0)}, P)[0] == "cpu"


def test_default_zero_base_disk_passes_disk_min():
    # diskio nền 0 vượt ZERO_BASE_MIN tính ×3 > disk_min mặc định (×2.7) → disk, kể cả khi cpu ×50
    assert fault_hint({"disk": L(3.0), "cpu": L(50.0)})[0] == "disk"
    # diskio nền khác 0 chỉ ×2.1 chưa đủ ngưỡng: không lấn mem mạnh
    assert fault_hint({"disk": L(2.1), "mem": L(9.5), "cpu": L(14.8)})[0] == "mem"
    # socket ×2 (lỗi khác kéo theo) chưa đủ ngưỡng mặc định
    assert fault_hint({"socket": L(2.0), "cpu": L(50.0)})[0] == "cpu"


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


def test_net_dominance_rule():
    # latency trội hẳn cpu / mem (log tỉ lệ ≥ 1.5 lần) → delay; sát nhau → giữ luật cũ
    assert fault_hint({"net": L(13.5), "cpu": L(1.6)})[0] == "delay"
    assert fault_hint({"net": L(34.0), "mem": L(1.4), "socket": L(1.4)})[0] == "delay"
    assert fault_hint({"net": L(9.2), "cpu": L(8.7)})[0] == "cpu"
    assert fault_hint({"net": L(12.6), "mem": L(9.5), "cpu": L(14.8)})[0] == "mem"
    # disk / socket đạt ngưỡng vẫn đứng trước
    assert fault_hint({"net": L(100.0), "disk": L(3.0)})[0] == "disk"
    # sàn ×5: CPU ×1.5 kèm latency ×4 (hàng đợi gần bão hòa) vẫn là cpu
    assert fault_hint({"cpu": L(1.5), "net": L(2.0)})[0] == "cpu"
    assert fault_hint({"cpu": L(1.5), "net": L(4.0)})[0] == "cpu"
    assert fault_hint({"cpu": L(1.5), "net": L(6.0)})[0] == "delay"
    # HintParams tự dựng không bật luật (net_over_res mặc định None)
    assert fault_hint({"net": L(13.5), "cpu": L(1.6)}, P)[0] == "cpu"


def test_net_dominance_off_for_live_signals():
    # cùng chuỗi tăng: replay (`cpu`) → delay; live (`cpu_cores`) → cpu như trước
    lat = _ms("latency_p99_seconds", 0.02, 50.0)
    for sig, want in (("cpu", "delay"), ("cpu_cores", "cpu")):
        ledger = EvidenceLedger()
        hint_evidence([lat, _ms(sig, 2.0, 1.5)], {"svc": CUT}, ledger)
        assert ledger.all()[0].ref["fault"] == want, sig


def test_net_dominance_off_when_live_lacks_cpu_series():
    # live chỉ còn memory_bytes + latency (không chuỗi cpu nào, vd. thiếu limit): không có tín hiệu chỉ-replay → luật tắt
    ledger = EvidenceLedger()
    hint_evidence([_ms("latency_p99_seconds", 0.02, 50.0), _ms("memory_bytes", 1e8, 1.5)], {"svc": CUT}, ledger)
    assert ledger.all()[0].ref["fault"] == "mem"
    # replay có chuỗi cpu không tăng: vẫn là replay → luật bật
    ledger = EvidenceLedger()
    hint_evidence([_ms("latency_p99_seconds", 0.02, 50.0), _ms("memory_bytes", 1e8, 1.5), _ms("cpu", 2.0, 1.0)],
                  {"svc": CUT}, ledger)
    assert ledger.all()[0].ref["fault"] == "delay"


def test_default_disk_min_below_zero_base_strength():
    # ngưỡng mặc định nằm hẳn dưới log 3, không dựa vào phép so bằng nhau giữa hai float
    assert DEFAULT.disk_min < math.log(3.0) - 0.05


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


# ---------------- luật bổ sung 06/12 `HINT_V2` (không bật mặc định; đặc trưng chuỗi gốc, chỉ replay) ----------------
def test_default_has_no_v2_rules():
    # Dev không đạt tiêu chí ghi trước (JOURNAL 06/12) → DEFAULT không bật luật nào của HINT_V2
    assert DEFAULT.mem_strong_min is None and DEFAULT.lat_frac_min is None and DEFAULT.socket_weak_ratio is None
    assert fault_hint({}, DEFAULT, {"lat_frac": 1.0})[0] is None


def test_shape_features_socket_and_latency_persistence():
    # nền nhiễu ±50 % → z < 3 (chưa `raised()`), nhưng sau mốc mọi điểm vượt p95 nền
    series = [_ms("socket", 10.0, 1.8, jitter=0.5), _ms("latency_p99_seconds", 0.02, 1.6, jitter=0.5), _ms("cpu", 2.0, 4.0)]
    f = shape_features(series, CUT)["svc"]
    assert math.isclose(f["socket_ratio"], 1.8) and math.isclose(f["socket_delta"], 8.0)
    assert f["lat_frac"] == 1.0
    assert "socket" not in group_strengths(series, CUT)["svc"] and "net" not in group_strengths(series, CUT)["svc"]


def test_weak_socket_rule_replaces_cpu():
    shape = {"socket_ratio": 1.6, "socket_delta": 7.0}
    assert fault_hint({"cpu": L(15.0)}, HINT_V2, shape)[0] == "socket"
    # tăng tương đối mà ít socket tuyệt đối (lỗi cpu thật: ×1.47 nhưng +1.9) → cpu
    assert fault_hint({"cpu": L(15.0)}, HINT_V2, {"socket_ratio": 1.47, "socket_delta": 1.9})[0] == "cpu"
    # mem đủ mạnh vẫn đứng trước; HintParams tự dựng không bật luật
    assert fault_hint({"cpu": L(15.0), "mem": L(4.0)}, HINT_V2, shape)[0] == "mem"
    assert fault_hint({"cpu": L(15.0)}, P, shape)[0] == "cpu"


def test_persistent_latency_rules():
    steady = {"lat_frac": 0.9}
    assert fault_hint({}, HINT_V2, steady)[0] == "delay"  # trước đây None
    assert fault_hint({}, HINT_V2, {"lat_frac": 0.5})[0] is None
    assert fault_hint({"mem": L(1.3)}, HINT_V2, steady)[0] == "delay"  # RAM tăng rất yếu → lỗi mạng
    assert fault_hint({"cpu": L(8.0)}, HINT_V2, steady)[0] == "cpu"  # cpu thật (≥ ×1.5) giữ nguyên
    assert fault_hint({"cpu": L(1.3), "socket": L(3.0)}, HINT_V2, steady)[0] == "socket"
    assert fault_hint({}, P, steady)[0] is None


def test_strong_mem_before_net_dominance():
    # memory leak ×11 kéo CPU ×9.3 và latency ×90: trước đây luật latency trội trả delay
    strengths = {"net": L(90.0), "mem": L(11.0), "cpu": L(9.3)}
    assert fault_hint(strengths, HINT_V2)[0] == "mem"
    assert fault_hint(strengths)[0] == "delay"  # DEFAULT giữ hành vi cũ
    # mem chỉ ×4 (dưới ×7) → luật latency trội như cũ
    assert fault_hint({"net": L(90.0), "mem": L(4.0), "cpu": L(3.0)}, HINT_V2)[0] == "delay"


def test_new_rules_off_for_live_signals():
    # latency tăng nhẹ mà bền, tài nguyên phẳng: replay (`cpu`) → delay; live (`cpu_cores`) → không rõ như trước
    lat = _ms("latency_p99_seconds", 0.02, 1.6, jitter=0.5)
    for sig, want in (("cpu", "delay"), ("cpu_cores", None)):
        ledger = EvidenceLedger()
        hint_evidence([lat, _ms(sig, 2.0, 1.0)], {"svc": CUT}, ledger, HINT_V2)
        (e,) = ledger.all()
        assert e.ref["fault"] == want, sig
        assert ("latency vượt nền 100% thời gian sau mốc" in e.text) == (want == "delay")
