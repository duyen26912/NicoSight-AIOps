"""G4-11: hàm độ lệch dùng chung (src/evidence/deviation.py) — chuyển nguyên từ scripts/build_train_cards.py."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from scripts import build_train_cards as btc
from src.datasources.base import MetricSeries, Sample
from src.evidence import deviation as dv

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def _series(values: list[float], signal: str, service: str = "svc") -> MetricSeries:
    return MetricSeries(service, signal, [Sample(T0 + timedelta(seconds=i), v) for i, v in enumerate(values)])


def test_deviation_matches_cards():
    t_a = T0 + timedelta(seconds=10)
    up, flat = dv.deviations([_series([1.0] * 10 + [3.0] * 5, "cpu"), _series([1.0] * 15, "memory_bytes")], t_a)
    assert (up.service, up.signal) == ("svc", "cpu") and dv.level(up) == 2
    assert dv.describe(up).startswith("CPU: tăng rất mạnh")
    assert dv.level(flat) == 0 and dv.describe(flat) == "memory: bình thường"


def test_cards_script_reexports_shared_module():
    # scripts/build_train_cards.py dùng đúng hàm / hằng của module chung (thẻ sinh lại y hệt).
    for name in ("Deviation", "deviations", "level", "describe", "Z_WEAK", "Z_STRONG", "REL_WEAK", "REL_STRONG",
                 "Z_CAP", "SIGNAL_LABELS"):
        assert getattr(btc, name) is getattr(dv, name), name
