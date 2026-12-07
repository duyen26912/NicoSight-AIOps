"""G6-17 H: chat neo cửa sổ incident — khung giờ tuyệt đối cho tool telemetry, mặc định đọc cửa sổ incident khi chat
cạnh trang incident, giờ in kèm ngày + "UTC", ngữ cảnh incident ưu tiên evidence kết luận trích.

Datasource, K8s và LLM đều giả (dùng lại `World` / `PromDS` / `FakeK8s` của test_chat_telemetry).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from src.agents.nodes.runtime import ChatRuntime
from src.agents.tools import chat_tools as ct
from src.agents.tools.chat_aiops import _evidence_lines, incident_anchor
from src.config import Settings
from src.datasources.base import LogLine
from src.models.rca import Evidence, RCAResult, RunResult
from src.services.incident_context import window_of
from tests.conftest import ScriptedChat, make_test_graph
from tests.fixtures.fake_datasource import ROOT_CAUSE
from tests.test_agents.test_chat_telemetry import NOW, FakeK8s, PromDS, World, event

ALERT = NOW - timedelta(hours=2)  # sự cố đã qua 2 giờ: "N phút gần nhất" không còn thấy gì
ANCHOR = ct.ChatAnchor("inc-abc123", ALERT, ALERT - timedelta(minutes=30), ALERT + timedelta(minutes=25))


def anchored(world: World, anchor: ct.ChatAnchor | None = ANCHOR) -> World:
    world.ctx.anchor = anchor
    return world


def last_call(ds, kind):
    return next(args for k, args in reversed(ds.calls) if k == kind)


# ---------------- định dạng giờ ----------------
def test_times_carry_date_and_utc():
    at = datetime(2026, 12, 6, 15, 18, 10, tzinfo=UTC)
    assert ct.fmt_utc(at) == "06/12 15:18:10 UTC"
    assert ct.fmt_utc(None) == "-"
    from src.agents.tools.chat_telemetry import _ts

    assert _ts(at) == "06/12 15:18:10 UTC"
    w = ct.TimeWindow(at - timedelta(minutes=30), at)
    assert ct.fmt_span(w) == "06/12 14:48–15:18 UTC"


def test_k8s_event_lines_show_date_and_utc():
    k8s = FakeK8s([event(f"{ROOT_CAUSE}-abc", "OOMKilled", 5)])
    out = World(k8s=k8s).run("get_k8s_events").content
    t = NOW - timedelta(minutes=5)
    assert f"- {t:%d/%m %H:%M:%S} UTC Warning OOMKilled" in out


def test_promql_range_shows_dated_utc_window():
    ds = PromDS(result=[{"metric": {"service": "frontend"}, "values": [[NOW.timestamp(), "1"]]}])
    out = World(ds).run("query_promql", query="up", minutes=30).content
    assert f"{NOW - timedelta(minutes=30):%d/%m %H:%M}–{NOW:%H:%M} UTC" in out
    assert "UTC UTC" not in out


# ---------------- khung tuyệt đối ----------------
def test_promql_absolute_start_end():
    ds = PromDS()
    start, end = ALERT - timedelta(minutes=10), ALERT + timedelta(minutes=20)
    res = World(ds).run("query_promql", query="up", start=start.isoformat(), end=end.isoformat())
    assert res.ok, res.content
    _q, window, step = last_call(ds, "query_range")
    assert (window.start, window.end) == (start, end) and step >= 15


def test_promql_around_with_length_and_instant_at():
    ds = PromDS()
    w = World(ds)
    assert w.run("query_promql", query="up", around=ALERT.isoformat(), minutes=20).ok
    _q, window, _step = last_call(ds, "query_range")
    assert (window.start, window.end) == (ALERT - timedelta(minutes=10), ALERT + timedelta(minutes=10))
    assert w.run("query_promql", query="up", around=ALERT.isoformat(), minutes=0).ok
    assert last_call(ds, "query") == ("up", ALERT)


@pytest.mark.parametrize("args, msg", [
    ({"start": (NOW + timedelta(minutes=5)).isoformat()}, "tương lai"),
    ({"start": (NOW - timedelta(days=5)).isoformat(), "end": (NOW - timedelta(days=4)).isoformat()}, "3 ngày"),
    ({"start": "hôm qua"}, "không đọc được"),
])
def test_absolute_window_guardrails(args, msg):
    res = World().run("query_promql", query="up", **args)
    assert not res.ok and res.error == "bad_args" and msg in res.content


def test_long_absolute_window_is_capped():
    ds = PromDS()
    res = World(ds).run("query_promql", query="up", start=(NOW - timedelta(hours=10)).isoformat(), end=NOW.isoformat())
    assert res.ok and "rút còn 360 phút" in res.content
    assert last_call(ds, "query_range")[1].duration == timedelta(minutes=360)


def test_reused_tool_reads_absolute_window_outside_default():
    """Tool dùng lại của investigator (golden signals) đọc được khung tuyệt đối ngoài cửa sổ mặc định của chat."""
    w = World()
    start, end = ALERT - timedelta(minutes=5), ALERT + timedelta(minutes=10)
    res = w.run("get_golden_signals", service=ROOT_CAUSE, start=start.isoformat(), end=end.isoformat())
    assert res.ok, res.content
    assert res.content.startswith("Khung giờ (khung giờ hỏi:")
    windows = [args[0] for k, args in w.ds.calls if k == "metrics"]
    assert windows and windows[-1].start == start and windows[-1].end == end


# ---------------- mặc định neo cửa sổ incident ----------------
def test_anchored_promql_defaults_to_incident_window():
    ds = PromDS()
    res = anchored(World(ds)).run("query_promql", query="up")
    assert res.ok and "cửa sổ incident inc-abc123" in res.content
    _q, window, _step = last_call(ds, "query_range")
    assert (window.start, window.end) == (ANCHOR.start, ANCHOR.end)


def test_unanchored_promql_default_still_instant_now():
    ds = PromDS()
    assert World(ds).run("query_promql", query="up").ok
    assert last_call(ds, "query") == ("up", NOW)


def test_explicit_minutes_still_means_now_when_anchored():
    ds = PromDS()
    assert anchored(World(ds)).run("query_promql", query="up", minutes=30).ok
    _q, window, _step = last_call(ds, "query_range")
    assert window.end == NOW and window.duration == timedelta(minutes=30)


def test_anchored_k8s_events_read_incident_window():
    old = event(f"{ROOT_CAUSE}-abc", "OOMKilled", 115)  # 5' sau alert: trong cửa sổ incident
    recent = event(f"{ROOT_CAUSE}-abc", "BackOff", 3)  # bây giờ: ngoài cửa sổ incident
    out = anchored(World(k8s=FakeK8s([old, recent]))).run("get_k8s_events").content
    assert "OOMKilled" in out and "BackOff" not in out and "cửa sổ incident inc-abc123" in out
    # không truyền gì ở chat chung: 60 phút gần nhất như cũ
    plain = World(k8s=FakeK8s([old, recent])).run("get_k8s_events").content
    assert "BackOff" in plain and "OOMKilled" not in plain


def test_anchored_k8s_events_empty_mentions_ttl():
    out = anchored(World(k8s=FakeK8s([]))).run("get_k8s_events").content
    assert "khoảng 1 giờ" in out


def test_anchored_logs_capped_around_alert_and_filtered_by_time():
    def line(at, text):
        return LogLine(ROOT_CAUSE, f"{ROOT_CAUSE}-abc", f"{at:%Y-%m-%dT%H:%M:%S}.123456789Z {text}")

    lines = [line(ALERT - timedelta(minutes=35), "quá sớm"), line(ALERT + timedelta(minutes=2), "lỗi lúc sự cố"),
             line(NOW - timedelta(minutes=1), "bây giờ")]
    ds = PromDS(logs=lines)
    res = anchored(World(ds)).run("fetch_logs", service=ROOT_CAUSE)
    assert res.ok and "lỗi lúc sự cố" in res.content
    assert "quá sớm" not in res.content and "bây giờ" not in res.content
    _svc, window, _limit = last_call(ds, "logs")
    # cửa sổ incident 55' ≤ 60': giữ nguyên
    assert (window.start, window.end) == (ANCHOR.start, ANCHOR.end)
    long = ct.ChatAnchor("inc-abc123", ALERT, ALERT - timedelta(minutes=30), ALERT + timedelta(minutes=90))
    anchored(World(ds), long).run("fetch_logs", service=ROOT_CAUSE)
    _svc, window, _limit = last_call(ds, "logs")
    assert (window.start, window.end) == (ALERT - timedelta(minutes=15), ALERT + timedelta(minutes=45))


def test_anchored_reused_tool_reads_incident_window():
    w = anchored(World())
    assert w.ctx.window() == ANCHOR.window
    assert w.run("get_golden_signals", service=ROOT_CAUSE).ok
    assert w.ctx.investigation().window == ANCHOR.window


def test_incident_anchor_uses_window_of():
    w = World()
    starts = NOW - timedelta(hours=3)
    inc_id = w.alert("fp1", starts_at=starts).incident.id
    anchor = incident_anchor(w.ctx, inc_id)
    inc = w.incidents.get_incident(inc_id)
    alert_time, win = window_of(inc, NOW)
    assert anchor == ct.ChatAnchor(inc_id, alert_time, win.start, win.end)
    assert anchor.alert_time == starts and anchor.end == starts + timedelta(minutes=90)
    assert incident_anchor(w.ctx, "inc-khongco") is None
    assert ct.ChatAnchor.from_state(anchor.to_state()) == anchor
    assert ct.ChatAnchor.from_state({}) is None and ct.ChatAnchor.from_state({"start": "x"}) is None


# ---------------- prompt + graph ----------------
def test_system_prompt_states_anchor_window():
    rt = ChatRuntime(settings_fn=lambda: Settings(_env_file=None))
    assert "60 phút gần nhất" in rt.system_prompt(4)
    text = rt.system_prompt(4, "tóm tắt", ANCHOR)
    assert "cửa sổ incident" in text and ct.fmt_span(ANCHOR.window) in text and "`minutes`" in text
    assert "{{" not in text


async def test_graph_passes_incident_window_to_tools():
    ds = PromDS()
    chat = ScriptedChat([{"tool_calls": [{"name": "query_promql", "args": {"query": "up"}}]}, {"answer": "ok"}])
    graph = make_test_graph(chat, ds=ds)
    out = await graph.ainvoke({"query": "golden signals?", "incident_context": "inc", "incident_window":
                               ANCHOR.to_state()})
    assert out["tool_trace"][0]["ok"], out["tool_trace"]
    _q, window, _step = last_call(ds, "query_range")
    assert (window.start, window.end) == (ANCHOR.start, ANCHOR.end)
    assert "gắn với incident inc-abc123" in chat.calls[0][0]["content"]


# ---------------- ngữ cảnh incident: evidence ----------------
def _rca(n: int, cited: list[str], summary: str = "") -> RCAResult:
    ev = [Evidence(id=f"m-{i}", source="metrics", service=ROOT_CAUSE, text=f"dấu hiệu {i}") for i in range(1, n + 1)]
    return RCAResult(incident_id="inc-x", mode="live", uncertain_reason="insufficient_sources", evidence=ev,
                     runs=[RunResult(evidence_ids=cited)],
                     summary=summary)


def test_evidence_context_puts_cited_first_and_says_what_is_left():
    lines = _evidence_lines(_rca(14, ["m-13", "m-14"], summary="xem [m-12]"))
    shown = [ln for ln in lines if ln.startswith("- [")]
    assert [ln.split("]")[0][3:] for ln in shown[:3]] == ["m-12", "m-13", "m-14"]
    assert all("(kết luận trích)" in ln for ln in shown[:3]) and len(shown) == 10
    assert lines[-1].startswith("(còn 4 bằng chứng, hỏi theo id") and "get_evidence" in lines[-1]


def test_evidence_context_no_truncation_note_when_all_fit():
    lines = _evidence_lines(_rca(5, []))
    assert len([ln for ln in lines if ln.startswith("- [")]) == 5 and not any("còn" in ln for ln in lines)


def test_get_evidence_tool_reads_by_id():
    w = World()
    inc = w.alert("fp1").incident.id
    gen = w.incidents.start_diagnosis(inc, "test").generation
    w.incidents.finish_diagnosis(inc, gen, _rca(12, ["m-2"]).model_copy(update={"incident_id": inc}))
    res = w.run("get_evidence", incident_id=inc, ids="m-11, m-2, m-99")
    assert res.ok, res.content
    assert "[m-11]" in res.content and "[m-2] (kết luận trích)" in res.content and "[m-99]: không có" in res.content
    assert not w.run("get_evidence", incident_id=inc, ids="abc").ok
