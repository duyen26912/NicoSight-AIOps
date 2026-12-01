"""G4-02.2: tool chỉ đọc cho agent ReAct — từng tool (có dữ liệu / rỗng / nguồn lỗi), allowlist, schema."""

from __future__ import annotations

import pytest

from src.agents.collect import collect_evidence
from src.agents.diagnose import DiagnoseConfig, InvestigationContext
from src.agents.tools import RISKY_TOOL_NAMES
from src.agents.tools import observability as obs
from src.evidence.ledger import EvidenceLedger
from src.evidence.ranking import rank_suspects
from src.evidence.topology import build_service_graph
from src.models.incident import Alert
from tests.fixtures.fake_datasource import ROOT_CAUSE, FakeDataSource
from tests.test_agents.test_collect_refactor import BrokenLogs, LiveLike

READ_METHODS = {"metrics", "topology", "logs", "traces", "resources", "pods", "edge_latency"}


class Empty(FakeDataSource):
    def metrics(self, window, services=None):
        self.calls.append(("metrics", (window, tuple(services or ()))))
        return []

    def logs(self, service, window, limit=200):
        self.calls.append(("logs", (service, window, limit)))
        return []

    def traces(self, service, window, limit=20):
        self.calls.append(("traces", (service, window, limit)))
        return []


def make_ctx(ds=None, *, use_rag: bool = True, alerts=None) -> InvestigationContext:
    ds = ds or FakeDataSource()
    w = ds.window()
    graph = build_service_graph(FakeDataSource().topology(w))
    top5 = rank_suspects(FakeDataSource(), w, graph=graph)
    return InvestigationContext(ds=ds, window=w, graph=graph, top5=top5, ledger=EvidenceLedger(),
                                alerts=alerts or [], config=DiagnoseConfig(use_rag=use_rag))


# ---------------- schema / allowlist ----------------
def test_schema_comes_from_one_place_for_both_protocols():
    native = obs.openai_tools()
    assert {t["function"]["name"] for t in native} == obs.READ_ONLY_TOOL_NAMES == set(obs.TOOLS)
    for t in native:
        params = t["function"]["parameters"]
        assert params["type"] == "object" and params["additionalProperties"] is False
        assert set(params["required"]) <= set(params["properties"])
    catalog = obs.render_tool_catalog()
    assert all(f"`{name}(" in catalog for name in obs.TOOLS)
    assert not (obs.READ_ONLY_TOOL_NAMES & RISKY_TOOL_NAMES)


@pytest.mark.parametrize("name", [*sorted(RISKY_TOOL_NAMES), "rollout_restart", "scale", "scale_deployment",
                                  "delete_pod", "kubectl_exec", "approve_proposal", "patch_deployment"])
def test_write_tools_are_refused_without_touching_anything(name):
    ds = FakeDataSource()
    ctx = make_ctx(ds)
    res = obs.run_tool(ctx, name, {"target": ROOT_CAUSE, "replicas": 10})
    assert not res.ok and res.error == "write_forbidden" and "TỪ CHỐI" in res.content
    assert ds.calls == [] and len(ctx.ledger) == 0


@pytest.mark.parametrize("name", ["get_weather", "", "python", "get_golden_signal"])
def test_unknown_tool_is_a_structured_error(name):
    res = obs.run_tool(make_ctx(), name, {})
    assert not res.ok and res.error == "unknown_tool" and "get_golden_signals" in res.content


@pytest.mark.parametrize("args", [None, {}, "paymentservice", {"service": ROOT_CAUSE, "foo": 1},
                                  {"service": 3}, {"service": "kube-apiserver"},
                                  {"service": ROOT_CAUSE, "start": "lúc nào đó"},
                                  {"service": ROOT_CAUSE, "start": "23:00", "end": "22:00"}])
def test_bad_args_are_structured_errors(args):
    res = obs.run_tool(make_ctx(), "get_golden_signals", args)
    assert not res.ok and res.error == "bad_args" and res.content.startswith("LỖI THAM SỐ")


def test_integer_args_are_validated():
    ctx = make_ctx()
    assert obs.run_tool(ctx, "get_error_logs", {"service": ROOT_CAUSE, "limit": 0}).error == "bad_args"
    assert obs.run_tool(ctx, "get_error_logs", {"service": ROOT_CAUSE, "limit": True}).error == "bad_args"
    assert obs.run_tool(ctx, "get_error_logs", {"service": ROOT_CAUSE, "limit": "50"}).ok


# ---------------- từng tool ----------------
def test_golden_signals_reuse_collect_wording_and_ids():
    ds = FakeDataSource()
    ctx = make_ctx(ds)
    collect_evidence(ds, ctx.window, ctx.graph, ctx.top5, [], ctx.ledger)
    before = len(ctx.ledger)
    res = obs.run_tool(ctx, "get_golden_signals", {"service": ROOT_CAUSE})
    assert res.ok and res.evidence_ids and len(ctx.ledger) == before  # cùng quan sát → cùng ID, không thêm dòng
    assert all(ctx.ledger.get(i).service == ROOT_CAUSE for i in res.evidence_ids)
    assert "[bất thường]" in res.content and all(f"[{i}]" in res.content for i in res.evidence_ids)


def test_golden_signals_sub_window_and_empty_source():
    ctx = make_ctx()
    res = obs.run_tool(ctx, "get_golden_signals", {"service": ROOT_CAUSE, "start": "01:45", "end": "02:07"})
    assert res.ok and res.evidence_ids and res.args["start"] == "01:45"
    empty = obs.run_tool(make_ctx(Empty()), "get_golden_signals", {"service": ROOT_CAUSE})
    assert empty.ok and not empty.evidence_ids and "Không có chuỗi" in empty.content


def test_resources_and_pods_say_no_data_when_source_lacks_them():
    ctx = make_ctx()
    for name in ("get_resources", "get_pod_status"):
        res = obs.run_tool(ctx, name, {"service": ROOT_CAUSE})
        assert res.ok and "không có dữ liệu" in res.content and not res.evidence_ids
    live = make_ctx(LiveLike())
    res = obs.run_tool(live, "get_resources", {"service": ROOT_CAUSE})
    assert res.ok and "memory/limit" in res.content and "[bất thường]" in res.content
    pods = obs.run_tool(live, "get_pod_status", {"service": ROOT_CAUSE})
    assert pods.ok and "OOMKilled" in pods.content and pods.evidence_ids[0].startswith("l-")


def test_error_logs_with_data_empty_and_broken_source():
    ds = FakeDataSource()
    res = obs.run_tool(make_ctx(ds), "get_error_logs", {"service": ROOT_CAUSE, "limit": 500})
    assert res.error == "bad_args"  # vượt maximum
    res = obs.run_tool(make_ctx(ds), "get_error_logs", {"service": ROOT_CAUSE, "limit": 50})
    assert res.ok and "OOMKilled" in res.content and ("logs", (ROOT_CAUSE, ds.window(), 50)) in ds.calls
    empty = obs.run_tool(make_ctx(Empty()), "get_error_logs", {"service": ROOT_CAUSE})
    assert empty.ok and "không thấy dòng log lỗi" in empty.content
    broken = obs.run_tool(make_ctx(BrokenLogs()), "get_error_logs", {"service": ROOT_CAUSE})
    assert not broken.ok and broken.error == "source_error" and "ConnectionError" in broken.content


def test_traces_with_data_empty_and_uninstrumented():
    res = obs.run_tool(make_ctx(), "get_traces", {"service": ROOT_CAUSE})
    assert res.ok and res.evidence_ids[0].startswith("t-") and "trace gần nhất" in res.content
    empty = obs.run_tool(make_ctx(Empty()), "get_traces", {"service": ROOT_CAUSE})
    assert empty.ok and "Không có trace" in empty.content
    ctx = make_ctx(alerts=[Alert(source="alertmanager", dedup_key="x", name="A", service="cartservice")])
    res = obs.run_tool(ctx, "get_traces", {"service": "cartservice"})
    assert res.ok and "không phát span" in res.content and not res.evidence_ids


def test_neighbors_record_topology_evidence():
    ctx = make_ctx()
    res = obs.run_tool(ctx, "get_neighbors", {"service": "checkoutservice"})
    assert res.ok and res.evidence_ids == ["g-1"]
    text = ctx.ledger.get("g-1").text
    assert "được gọi bởi frontend" in text and "paymentservice" in text and "user" not in text


def test_edge_errors_with_latency_and_without():
    res = obs.run_tool(make_ctx(LiveLike()), "get_edge_errors", {"service": ROOT_CAUSE})
    assert res.ok and "checkoutservice → paymentservice" in res.content and "[bất thường]" in res.content
    assert "frontend → currencyservice" not in res.content  # chỉ cạnh chạm service được hỏi
    none = obs.run_tool(make_ctx(), "get_edge_errors", {"service": "productcatalogservice"})
    assert none.ok and "Không có cạnh gọi" in none.content


def test_search_knowledge_respects_use_rag_and_returns_references(tmp_path, monkeypatch):
    assert obs.run_tool(make_ctx(use_rag=False), "search_knowledge", {"query": "oom"}).error == "rag_disabled"
    (tmp_path / "memory.md").write_text("# Memory\n\n## OOMKilled\nPod bị OOMKilled: kiểm memory limit.\n\n"
                                        "## CPU\nThrottle cao.\n", encoding="utf-8")
    monkeypatch.setattr(obs, "RUNBOOK_DIR", tmp_path)
    obs._runbook_sections.cache_clear()
    try:
        res = obs.run_tool(make_ctx(), "search_knowledge", {"query": "pod OOMKilled memory", "k": 2})
        assert res.ok and res.references[0] == "rb:memory#0" and "memory limit" in res.content
        assert not res.evidence_ids  # runbook không phải evidence của sự cố
        miss = obs.run_tool(make_ctx(), "search_knowledge", {"query": "zzzz qqqq"})
        assert miss.ok and not miss.references and "Không có runbook" in miss.content
    finally:
        obs._runbook_sections.cache_clear()


def test_results_are_truncated(monkeypatch):
    monkeypatch.setattr(obs, "MAX_RESULT_CHARS", 120)
    res = obs.run_tool(make_ctx(), "get_golden_signals", {"service": ROOT_CAUSE})
    assert res.ok and len(res.content) <= 120 and "cắt bớt" in res.content


def test_tools_only_call_read_methods():
    ds = LiveLike()
    ctx = make_ctx(ds)
    for name, args in [("get_golden_signals", {"service": ROOT_CAUSE}), ("get_resources", {"service": ROOT_CAUSE}),
                       ("get_pod_status", {"service": ROOT_CAUSE}), ("get_error_logs", {"service": ROOT_CAUSE}),
                       ("get_traces", {"service": ROOT_CAUSE}), ("get_neighbors", {"service": ROOT_CAUSE}),
                       ("get_edge_errors", {"service": ROOT_CAUSE}), ("search_knowledge", {"query": "oom"})]:
        assert obs.run_tool(ctx, name, args).ok, name
    assert {c[0] for c in ds.calls} <= READ_METHODS
