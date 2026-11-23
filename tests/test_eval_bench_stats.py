"""G3-16: thống kê bench (eval/bench/stats.py) — bootstrap CI, McNemar exact, Holm."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval/bench"))
import stats as s  # noqa: E402


def test_bootstrap_ci_brackets_mean_and_deterministic():
    xs = [True] * 21 + [False] * 9
    lo, hi = s.bootstrap_ci(xs, n=2000)
    assert lo < 0.7 < hi
    assert s.bootstrap_ci(xs, n=2000) == (lo, hi)


def test_bootstrap_ci_all_true():
    assert s.bootstrap_ci([True] * 10, n=500) == (1.0, 1.0)


def test_bootstrap_ci_empty_raises():
    with pytest.raises(ValueError):
        s.bootstrap_ci([])


def test_mcnemar_identical_is_one():
    assert s.mcnemar_exact([True, False] * 10, [True, False] * 10) == 1.0


def test_mcnemar_known_value():
    # 6 cặp a-đúng-b-sai, 0 cặp ngược lại → p = 2 · 0.5^6
    assert s.mcnemar_exact([True] * 6 + [False] * 4, [False] * 10) == pytest.approx(0.03125)


def test_mcnemar_symmetric_and_capped():
    a, b = [True, True, False, True], [False, True, True, False]
    assert s.mcnemar_exact(a, b) == s.mcnemar_exact(b, a) <= 1.0


def test_mcnemar_length_mismatch_raises():
    with pytest.raises(ValueError):
        s.mcnemar_exact([True], [True, False])


def test_holm_adjusts_and_keeps_monotone():
    assert s.holm({"a": 0.01, "b": 0.04, "c": 0.03}) == pytest.approx({"a": 0.03, "b": 0.06, "c": 0.06})


def test_holm_caps_at_one():
    assert s.holm({"a": 0.6, "b": 0.7}) == {"a": 1.0, "b": 1.0}
