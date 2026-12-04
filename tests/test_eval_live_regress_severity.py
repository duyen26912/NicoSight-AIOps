"""G5-37: bảng severity dùng để hồi quy (eval/live/regress.py) phải khớp rule Prometheus đang commit."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from eval.live import regress
from src.models.incident import Alert

RULES = Path(__file__).resolve().parents[1] / "infra/manifests/monitoring"


def _alert_rules() -> list[dict]:
    out = []
    for f in sorted(RULES.glob("rules-*.yaml")):
        for g in yaml.safe_load(f.read_text(encoding="utf-8"))["spec"]["groups"]:
            out += [r for r in g["rules"] if "alert" in r]
    return out


def test_severity_table_matches_rules():
    rules = _alert_rules()
    assert rules
    for r in rules:
        sev = r["labels"]["severity"]
        if r["alert"] == "ServiceLatencyP99High":
            m = re.search(r'service(=~|!~)"([^"]+)"', r["expr"])
            assert m and set(m.group(2).split("|")) == regress.LATENCY_SEV1_SERVICES
            assert sev == ("error" if m.group(1) == "=~" else "warning")
        else:
            assert regress.G5_37_SEVERITY[r["alert"]] == sev, r["alert"]
    assert {r["alert"] for r in rules} - {"ServiceLatencyP99High"} == set(regress.G5_37_SEVERITY)


def test_sev0_only_user_visible_frontend_rules():
    """SEV0 (`critical`) chỉ dành cho lỗi người dùng thấy trên site (PRD 8.3)."""
    assert {r["alert"] for r in _alert_rules() if r["labels"]["severity"] == "critical"} == {
        "FrontendHTTP5xxRateHigh", "FrontendErrorBudgetBurn"}


def _alert(name, service, severity="critical", source="alertmanager"):
    return Alert(source=source, dedup_key=f"{name}-{service}", name=name, service=service, severity=severity)


def test_remap_severity():
    alerts = [
        _alert("ServiceErrorRateHigh", "cartservice"),
        _alert("ServiceLatencyP99High", "checkoutservice"),
        _alert("ServiceLatencyP99High", "cartservice", "warning"),
        _alert("PodNotReady", "recommendationservice", "warning"),
        _alert("FrontendHTTP5xxRateHigh", "frontend"),
        _alert("KubeSomethingDefault", "x", "info"),
        _alert("cartservice:errors", "cartservice", "warning", source="anomaly"),
    ]
    got = [a.severity for a in regress.remap_severity(alerts)]
    assert got == ["error", "error", "warning", "error", "critical", "info", "warning"]
    assert alerts[0].severity == "critical"  # không sửa tại chỗ


def test_alert_evidence_shows_sev_code_not_api_value():
    """Prompt RCA in mã SEV: `error` dễ bị đọc như alert về lỗi (G5-37, hồi quy Dev b1)."""
    from src.agents.collect import read_alerts

    class Sink:
        def __init__(self):
            self.texts = []

        def add(self, source, text, **kw):
            self.texts.append(text)

    sink = Sink()
    read_alerts([_alert("ServiceLatencyP99High", "frontend", "error")], sink)
    assert "(SEV1, firing)" in sink.texts[0] and "error" not in sink.texts[0]
