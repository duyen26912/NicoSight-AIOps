"""G5-06: interface tool chỉ đọc của agent chat — registry, allowlist, kiểm tham số, dùng lại tool của investigator."""

from __future__ import annotations

from datetime import timedelta

import pytest

from src.agents.tools import RISKY_TOOL_NAMES
from src.agents.tools import chat_tools as ct
from src.agents.tools.observability import Param, ToolArgError
from src.config import Settings
from tests.fixtures.fake_datasource import ROOT_CAUSE, FakeDataSource


def make_ctx(ds=None, **settings) -> ct.ChatContext:
    ds = ds or FakeDataSource()
    end = ds.window().end
    settings.setdefault("rag_enabled", False)
    return ct.ChatContext(settings=Settings(_env_file=None, **settings), datasource_factory=lambda: ds,
                          clock=lambda: end, knowledge_factory=lambda: None)


def test_registry_is_read_only_and_catalog_lists_every_tool():
    assert "list_services" in ct.CHAT_TOOLS and "get_golden_signals" in ct.CHAT_TOOLS
    assert not (set(ct.CHAT_TOOLS) & RISKY_TOOL_NAMES)
    assert not any(ct.obs.WRITE_NAME.search(n) for n in ct.CHAT_TOOLS)
    catalog = ct.render_tool_catalog()
    assert all(f"`{n}(" in catalog for n in ct.CHAT_TOOLS)
    for t in ct.CHAT_TOOLS.values():
        schema = t.parameters_schema()
        assert schema["additionalProperties"] is False and set(schema["required"]) <= set(schema["properties"])


def test_register_refuses_write_like_names_and_duplicates():
    with pytest.raises(ValueError, match="thao tác ghi"):
        ct.register(ct.ChatTool("restart_pod", "x", {}, lambda ctx: ""))
    with pytest.raises(ValueError, match="đã đăng ký"):
        ct.register(ct.ChatTool("list_services", "x", {}, lambda ctx: ""))


@pytest.mark.parametrize("name", [*sorted(RISKY_TOOL_NAMES), "rollout_restart", "scale_deployment", "kubectl",
                                  "kubectl_exec", "delete_pod", "approve_proposal", "run_command"])
def test_write_tools_are_refused_without_touching_anything(name):
    ds = FakeDataSource()
    res = ct.run_chat_tool(make_ctx(ds), name, {"target": ROOT_CAUSE})
    assert not res.ok and res.error == "write_forbidden" and "chỉ đọc" in res.content
    assert ds.calls == []


@pytest.mark.parametrize("name", ["get_weather", "", "get_golden_signal"])
def test_unknown_tool_is_a_structured_error(name):
    res = ct.run_chat_tool(make_ctx(), name, {})
    assert not res.ok and res.error == "unknown_tool" and "list_services" in res.content


def test_list_services_uses_live_topology_lazily():
    ds = FakeDataSource()
    ctx = make_ctx(ds)
    assert ds.calls == []  # chưa gọi tool thì chưa đọc gì
    res = ct.run_chat_tool(ctx, "list_services", {})
    assert res.ok and ROOT_CAUSE in res.content and "frontend" in res.content
    assert [c[0] for c in ds.calls] == ["topology"]


def test_reused_tool_reads_one_service_in_chat_window():
    ds = FakeDataSource()
    ctx = make_ctx(ds)
    res = ct.run_chat_tool(ctx, "get_golden_signals", {"service": ROOT_CAUSE})
    assert res.ok, res.content
    assert ctx.investigation().window.duration == timedelta(minutes=60)


@pytest.mark.parametrize("args, msg", [
    ({"service": "kube-apiserver"}, "không có trong app"),
    ({"service": "../kube-system"}, "không có trong app"),
    ({}, "thiếu tham số"),
    ({"service": ROOT_CAUSE, "namespace": "kube-system"}, "tham số lạ"),
])
def test_bad_args_are_refused_before_reading(args, msg):
    ds = FakeDataSource()
    res = ct.run_chat_tool(make_ctx(ds), "get_resources", args)
    assert not res.ok and res.error == "bad_args" and msg in res.content
    assert not any(c[0] != "topology" for c in ds.calls)  # chỉ đọc topology để biết service hợp lệ


def test_source_error_is_reported_not_raised():
    class Down(FakeDataSource):
        def topology(self, window):
            raise RuntimeError("prometheus down")

    res = ct.run_chat_tool(make_ctx(Down()), "list_services", {})
    assert not res.ok and res.error == "source_error" and "prometheus down" in res.content


def test_new_tool_plugs_in_with_validated_params():
    seen = {}

    def fn(ctx, service: str, limit: int = 5) -> str:
        seen.update(service=ctx.check_service(service), limit=limit)
        return "ok"

    tool = ct.ChatTool("get_demo_info", "demo", {"service": Param("string", "s", required=True),
                                                 "limit": Param("integer", "n", minimum=1, maximum=10)}, fn)
    ct.register(tool)
    try:
        ctx = make_ctx()
        assert ct.run_chat_tool(ctx, "get_demo_info", {"service": ROOT_CAUSE, "limit": "3"}).ok
        assert seen == {"service": ROOT_CAUSE, "limit": 3}
        res = ct.run_chat_tool(ctx, "get_demo_info", {"service": ROOT_CAUSE, "limit": 99})
        assert res.error == "bad_args"
    finally:
        del ct.CHAT_TOOLS["get_demo_info"]


def test_tool_arg_error_type_is_shared():
    assert ct.ToolArgError is ToolArgError


def test_search_knowledge_works_without_prometheus():
    class Down(FakeDataSource):
        def topology(self, window):
            raise RuntimeError("prometheus down")

    ds = Down()
    res = ct.run_chat_tool(make_ctx(ds, rag_enabled=True), "search_knowledge", {"query": "OOMKilled memory tăng dần"})
    assert res.ok and "rb-" in res.content  # runbook theo từ khoá khi chưa có kho pgvector
    assert ds.calls == []
