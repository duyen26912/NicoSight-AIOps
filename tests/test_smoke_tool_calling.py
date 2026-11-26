"""G4-02.1: scripts/smoke_tool_calling.py — phần không gọi mạng (thiếu key, tổng hợp, bảng)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import smoke_tool_calling as smoke  # noqa: E402


def _row(check, ok, cost=0.001, lat=2.0, cached=0, header=True, **kw):
    return {"check": check, "ok": ok, "input_tokens": 500, "output_tokens": 50, "cached_tokens": cached,
            "cost_usd": cost, "latency_s": lat, "cost_header": header, **kw}


def test_missing_key_exits_3(monkeypatch):
    monkeypatch.setattr(smoke, "llm_configured", lambda: False)
    assert smoke.main([]) == 3


def test_summary_recommends_native_only_when_needed_checks_pass():
    rows = [_row("native_basic", True), _row("final_choice_none", True, cached=400),
            {"check": "multi_round", "ok": True, "rounds": 4, "latency_s": 8.0, "cost_usd": 0.004},
            _row("json_protocol", True, cost=0.003, lat=4.0)]
    s = smoke.summarize(rows)
    assert s["recommend_protocol"] == "native" and s["prompt_cache_hit"] and s["cost_header_present"]
    assert s["cost_per_call_median_usd"] == 0.001 and s["estimate_6_rounds_usd"] == 0.006
    rows[1]["ok"] = False
    assert smoke.summarize(rows)["recommend_protocol"] == "json"
    rows[-1]["ok"] = False
    assert smoke.summarize(rows)["recommend_protocol"] == "single"


def test_render_has_one_line_per_check():
    rows = [_row("native_basic", True, tool_calls=["get_weather"]),
            {"check": "json_with_tools", "ok": False, "latency_s": 0.4, "error": "BadRequestError: ..."}]
    md = smoke.render(rows, smoke.summarize(rows))
    assert "| native_basic | có |" in md and "| json_with_tools | KHÔNG |" in md and "BadRequestError" in md
