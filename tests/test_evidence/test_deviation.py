"""G4-11: hàm độ lệch của gợi ý loại lỗi (src/evidence/deviation.py) — cùng thước với thẻ sự cố Train.

Thẻ Train sinh bằng `src/evidence/signature.py` (G4-08); hai module phải cho cùng độ lệch tới khi gộp làm một.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from src.datasources.base import MetricSeries, Sample
from src.evidence import deviation as dv
from src.evidence import signature as sg

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def _series(values: list[float], signal: str, service: str = "svc") -> MetricSeries:
    return MetricSeries(service, signal, [Sample(T0 + timedelta(seconds=i), v) for i, v in enumerate(values)])


def test_deviation_matches_cards():
    t_a = T0 + timedelta(seconds=10)
    up, flat = dv.deviations([_series([1.0] * 10 + [3.0] * 5, "cpu"), _series([1.0] * 15, "memory_bytes")], t_a)
    assert (up.service, up.signal) == ("svc", "cpu") and dv.level(up) == 2
    assert dv.describe(up).startswith("CPU: tăng rất mạnh")
    assert dv.level(flat) == 0 and dv.describe(flat) == "memory: bình thường"


def test_same_measure_as_train_cards():
    # Gợi ý loại lỗi (deviation.py) và thẻ Train (signature.py, G4-08) phải đo cùng thước: cùng hằng số, cùng độ lệch,
    # cùng mức và mô tả trên các tín hiệu thẻ có dùng (signature.py bỏ thêm `restarts` và chuỗi theo cạnh `a->b`).
    for name in ("Z_WEAK", "Z_STRONG", "REL_WEAK", "REL_STRONG", "Z_CAP"):
        assert getattr(sg, name) == getattr(dv, name), name
    # signature.py có thêm nhãn tín hiệu live (cpu_cores, …); nhãn chung phải trùng.
    assert {k: sg.SIGNAL_LABELS[k] for k in dv.SIGNAL_LABELS} == dv.SIGNAL_LABELS
    t_a = T0 + timedelta(seconds=10)
    series = [
        _series([1.0] * 10 + [3.0] * 5, "cpu"),
        _series([5.0, 6.0, 5.0, 7.0, 5.0, 6.0, 5.0, 6.0, 5.0, 6.0] + [9.0] * 5, "memory_bytes"),
        _series([0.0] * 10 + [2e5] * 5, "diskio"),
        _series([100.0] * 10 + [90.0] * 5, "socket", service="other"),
    ]
    ours, cards = dv.deviations(series, t_a), sg.deviations(series, t_a)
    assert [(d.service, d.signal, d.z, d.ratio) for d in ours] == [(d.service, d.signal, d.z, d.ratio) for d in cards]
    assert [dv.level(d) for d in ours] == [sg.level(d) for d in cards]
    assert [dv.describe(d) for d in ours] == [sg.describe(d) for d in cards]
