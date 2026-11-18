"""G3-03: paymentservice phải có khoảng trống RAM so với ngưỡng ContainerMemoryNearLimit ở trạng thái nền.

Bench b1 (finding F3): limit gốc 128Mi, nền đo được 100–108Mi (83–85%) = đúng ngưỡng alert 85% → alert bật/tắt khi
không có sự cố. Patch kustomize nâng limit; test này giữ cho patch không bị mất và ngưỡng còn khoảng cách.
"""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
OBSERVED_BASELINE_MI = 108  # nền cao nhất đo được ở b1 (18/11/2026)


def _mi(v: str) -> int:
    return int(v.removesuffix("Mi"))


def test_payment_limit_patched_with_margin_below_alert_threshold():
    kust = yaml.safe_load((ROOT / "infra/manifests/boutique/kustomization.yaml").read_text(encoding="utf-8"))
    patches = [p for p in kust["patches"] if p["target"].get("name") == "paymentservice"]
    ops = [op for p in patches for op in yaml.safe_load(p["patch"])]
    limit = next(op["value"] for op in ops if op["path"].endswith("/resources/limits/memory"))
    rules = (ROOT / "infra/manifests/monitoring/rules-saturation.yaml").read_text(encoding="utf-8")
    block = rules.split("alert: ContainerMemoryNearLimit", 1)[1].split("- alert:", 1)[0]
    threshold = float(re.search(r"\)\s*>\s*([0-9.]+)", block).group(1))
    assert OBSERVED_BASELINE_MI / _mi(limit) <= threshold - 0.2, (limit, threshold)


def test_memory_leak_scenario_still_exceeds_limit():
    doc = yaml.safe_load((ROOT / "infra/manifests/chaos-examples/payment-memory-leak.yaml").read_text(encoding="utf-8"))
    stress = doc["spec"]["stressChaos"]
    size_mb = int(stress["stressors"]["memory"]["size"].removesuffix("MB"))
    every_s = int(doc["spec"]["schedule"].removeprefix("@every ").removesuffix("s"))
    lives_s = int(stress["duration"].removesuffix("m")) * 60
    peak_mb = size_mb * (lives_s // every_s)  # số stressor sống cùng lúc x kích thước
    kust = (ROOT / "infra/manifests/boutique/kustomization.yaml").read_text(encoding="utf-8")
    limit = _mi(re.search(r"limits/memory\s+value:\s*(\d+Mi)", kust).group(1))
    assert 85 + peak_mb > limit * 1.1  # nền thấp nhất ~85Mi vẫn bị đẩy quá limit → OOM
