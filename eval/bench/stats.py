"""Thống kê bench (G3-16): bootstrap CI, McNemar exact cho so sánh từng cặp, hiệu chỉnh Holm; G4-02.4: CI chênh lệch ghép cặp.

PRD mục 9: 95% CI bằng bootstrap; so từng cặp bằng McNemar. Với 60 case, chênh dưới ~12 điểm % không coi là
"tốt hơn". Chỉ dùng stdlib (không scipy), xác định với cùng seed.
"""

from __future__ import annotations

import math
import random


def bootstrap_ci(hits: list[bool], n: int = 10_000, seed: int = 0, alpha: float = 0.05) -> tuple[float, float]:
    """Khoảng tin cậy percentile của tỉ lệ đúng (AC@k)."""
    if not hits:
        raise ValueError("bootstrap_ci cần ít nhất 1 case")
    rng = random.Random(seed)
    xs = [1 if h else 0 for h in hits]
    m = len(xs)
    means = sorted(sum(rng.choices(xs, k=m)) / m for _ in range(n))
    lo = means[int(math.floor(alpha / 2 * (n - 1)))]
    hi = means[int(math.ceil((1 - alpha / 2) * (n - 1)))]
    return lo, hi


def mcnemar_exact(a: list[bool], b: list[bool]) -> float:
    """p hai phía của McNemar exact: nhị thức trên các cặp bất đồng (a đúng b sai vs a sai b đúng)."""
    if len(a) != len(b):
        raise ValueError(f"hai vector khác độ dài: {len(a)} ≠ {len(b)}")
    b01 = sum(1 for x, y in zip(a, b) if x and not y)
    b10 = sum(1 for x, y in zip(a, b) if y and not x)
    n = b01 + b10
    if n == 0:
        return 1.0
    k = min(b01, b10)
    p = 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, p)


def holm(pvals: dict[str, float]) -> dict[str, float]:
    """p đã hiệu chỉnh Holm–Bonferroni (đơn điệu, kẹp ≤ 1)."""
    order = sorted(pvals, key=lambda k: pvals[k])
    m = len(order)
    out: dict[str, float] = {}
    running = 0.0
    for i, key in enumerate(order):
        running = max(running, min(1.0, (m - i) * pvals[key]))
        out[key] = running
    return out


def paired_bootstrap_diff_ci(a: list[bool], b: list[bool], n: int = 10_000, seed: int = 0,
                             alpha: float = 0.05) -> tuple[float, float]:
    """CI percentile của chênh lệch tỉ lệ đúng `mean(b) - mean(a)` khi lấy mẫu lại theo CẶP case (G4-02.4)."""
    if len(a) != len(b):
        raise ValueError(f"hai vector khác độ dài: {len(a)} ≠ {len(b)}")
    if not a:
        raise ValueError("paired_bootstrap_diff_ci cần ít nhất 1 case")
    rng = random.Random(seed)
    d = [(1 if y else 0) - (1 if x else 0) for x, y in zip(a, b)]
    m = len(d)
    diffs = sorted(sum(rng.choices(d, k=m)) / m for _ in range(n))
    return diffs[int(math.floor(alpha / 2 * (n - 1)))], diffs[int(math.ceil((1 - alpha / 2) * (n - 1)))]
