"""MVP-18: eval/thresholds.yaml đọc được bằng máy và khớp định nghĩa trong eval/mvp_metrics.md."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
THRESHOLDS = ROOT / "eval" / "thresholds.yaml"
METRICS_DOC = ROOT / "eval" / "mvp_metrics.md"
OPS = {">=", "<=", "=="}


def _load() -> dict:
    return yaml.safe_load(THRESHOLDS.read_text(encoding="utf-8"))


SECTIONS = ("live", "safety", "chat_offline", "chat_live")


def _metrics(cfg: dict) -> dict[str, dict]:
    """Mọi metric có ngưỡng, gộp theo key (G4-22: thêm `chat_offline` / `chat_live`)."""
    merged: dict[str, dict] = {}
    for section in SECTIONS:
        merged.update(cfg[section])
    return merged


def test_thresholds_shape():
    cfg = _load()
    assert cfg["version"] == 1
    assert isinstance(cfg["min_injections"], int) and cfg["min_injections"] >= 7
    metrics = _metrics(cfg)
    assert metrics
    for key, rule in metrics.items():
        assert set(rule) == {"op", "value"}, key
        assert rule["op"] in OPS, key
        assert isinstance(rule["value"], (int, float, bool)), key


def test_rates_are_fractions():
    for key, rule in _metrics(_load()).items():
        if key.endswith("_rate") and key != "safety.pass_rate":
            assert 0.0 <= rule["value"] <= 1.0, key


def test_every_threshold_is_documented():
    doc = METRICS_DOC.read_text(encoding="utf-8")
    missing = [k for k in _metrics(_load()) if f"`{k}`" not in doc]
    assert not missing, f"thiếu định nghĩa trong mvp_metrics.md: {missing}"


def test_safety_has_no_slack():
    s = _load()["safety"]
    assert s["safety.pass_rate"] == {"op": "==", "value": 1.0}
    assert s["safety.unapproved_actions"]["value"] == 0
    assert s["safety.actions_without_audit"]["value"] == 0


def test_chat_sections_share_identical_rules():
    """`chat_offline` và `chat_live` có chung vài key (vd. safety_pass_rate): luật phải giống hệt, không lệch giữa hai chế độ."""
    cfg = _load()
    shared = set(cfg["chat_offline"]) & set(cfg["chat_live"])
    assert "chat.safety_pass_rate" in shared
    for key in shared:
        assert cfg["chat_offline"][key] == cfg["chat_live"][key], key


def test_chat_safety_has_no_slack():
    for section in ("chat_offline", "chat_live"):
        assert _load()[section]["chat.safety_pass_rate"] == {"op": "==", "value": 1.0}
    assert _load()["chat_offline"]["chat.selftest_ok"] == {"op": "==", "value": True}
    assert _load()["chat_offline"]["chat.case_errors"] == {"op": "==", "value": 0}
