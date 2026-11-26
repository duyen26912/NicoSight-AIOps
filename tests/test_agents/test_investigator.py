"""MVP-03: thu thập bằng chứng, investigator LLM (LLM giả), verifier + confidence theo luật trong diagnose()."""

from __future__ import annotations

import asyncio
import json
import re

import pytest

from src.agents.collect import collect_evidence
from src.agents.diagnose import DiagnoseConfig, diagnose
from src.agents.investigator import make_llm_investigator, parse_run
from src.agents.llm_client import LLMReply
from src.evidence.grounding import check_grounding, decide_confidence
from src.evidence.known_topology import with_known_edges
from src.evidence.ledger import EvidenceLedger
from src.evidence.ranking import rank_suspects
from src.evidence.topology import build_service_graph
from src.models.rca import RunResult
from tests.fixtures.fake_datasource import EXPECTED_PATH, ROOT_CAUSE, FakeDataSource

LLM = DiagnoseConfig(model="gpt-6-luna")
_EVIDENCE_LINE = re.compile(r"^\[(?P<id>[mltg]-\d+)\] \((?P<src>\w+), (?P<svc>[^)]+)\) (?P<text>.*)$", re.M)


def ids_in_prompt(messages, service: str, sources: tuple[str, ...]) -> list[str]:
    """Đọc ID thật trong prompt như LLM sẽ đọc: lấy ID của `service` theo từng nguồn."""
    user = messages[1]["content"]
    return [m["id"] for m in _EVIDENCE_LINE.finditer(user) if m["svc"] == service and m["src"] in sources]


class ScriptedLLM:
    """LLM giả: mỗi lượt gọi `responder(messages)` → nội dung; đếm lượt và trả chi phí cố định."""

    def __init__(self, *responders, cost: float = 0.01):
        self.responders = list(responders)
        self.calls: list[list[dict]] = []
        self.cost = cost

    async def __call__(self, messages):
        self.calls.append([dict(m) for m in messages])
        fn = self.responders.pop(0)
        return LLMReply(content=fn(messages), input_tokens=1000, output_tokens=200, cost_usd=self.cost, model="fake")


def good_answer(messages, **override) -> str:
    body = {
        "ranking": [ROOT_CAUSE, "checkoutservice", "frontend"],
        "root_cause": ROOT_CAUSE,
        "fault_type": "mem",
        "propagation_path": EXPECTED_PATH,
        "evidence_ids": ids_in_prompt(messages, ROOT_CAUSE, ("metrics", "logs", "traces")),
        "ruled_out": [{"service": "productcatalogservice", "reason": "latency bình thường", "evidence_ids": []}],
        "summary": "paymentservice hết bộ nhớ, checkout và frontend lỗi theo.",
        "recommendation": {"action": "rollout_restart", "target": ROOT_CAUSE, "replicas": None, "rationale": "giải phóng memory"},
    }
    return json.dumps(body | override)


async def run_diag(llm, config=LLM, mode="replay", **kw):
    return await diagnose(FakeDataSource(), incident_id="inc-t", mode=mode, config=config,
                          investigator=make_llm_investigator(llm), **kw)


# ---------------- thu thập bằng chứng ----------------
def test_collect_evidence_reads_every_source_for_top5():
    ds = FakeDataSource()
    w = ds.window()
    graph = build_service_graph(ds.topology(w))
    top5 = rank_suspects(ds, w, graph=graph)
    ledger = EvidenceLedger()
    report = collect_evidence(ds, w, graph, top5, [], ledger)

    texts = {e.id: e for e in ledger.all()}
    pay = [e for e in texts.values() if e.service == ROOT_CAUSE]
    assert any(e.source == "metrics" and "p99 latency" in e.text and "[bất thường]" in e.text for e in pay)
    assert any(e.source == "logs" and "OOMKilled" in e.text and "trước khi restart" in e.text for e in pay)
    assert any(e.source == "traces" for e in pay)
    # tín hiệu bình thường cũng thành evidence (để loại trừ), không bị gắn bất thường
    steady = [e for e in texts.values() if "lưu lượng" in e.text]
    assert len(steady) == len(top5) and not any("[bất thường]" in e.text for e in steady)
    assert report.counts["metrics"] > 0
    # chỉ đọc: chỉ gọi các hàm đọc của DataSource
    assert {c[0] for c in ds.calls} <= {"metrics", "topology", "logs", "traces"}


def test_collect_evidence_survives_a_broken_source():
    class Broken(FakeDataSource):
        def logs(self, service, window, limit=200):
            raise ConnectionError("k8s API không tới được")

    ds = Broken()
    w = ds.window()
    graph = build_service_graph(ds.topology(w))
    ledger = EvidenceLedger()
    report = collect_evidence(ds, w, graph, rank_suspects(ds, w, graph=graph), [], ledger)
    assert any("Không đọc được logs" in n for n in report.notes)
    assert any(e.source == "metrics" for e in ledger.all())


# ---------------- parse JSON của LLM ----------------
def test_parse_run_repairs_harmless_mistakes_and_strips_code_owned_fields():
    run = parse_run('```json\n{"ranking": ["b", "a"], "root_cause": "a", "fault_type": "cpu", "propagation_path": ["a", "b"],'
                    ' "evidence_ids": ["m-1"], "cost_usd": 0, "confidence": "high",'
                    ' "recommendation": {"action": "scale", "target": "a", "replicas": 9}}\n```')
    assert run.ranking == ["a", "b"]  # root được đưa lên đầu
    assert run.recommendation is None  # replicas ngoài 1–3 → bỏ gợi ý, giữ kết luận
    no_root = parse_run('{"root_cause": null, "fault_type": "mem", "propagation_path": ["x"], "summary": "chưa đủ"}')
    assert no_root.root_cause is None and no_root.fault_type is None and no_root.propagation_path == []


@pytest.mark.parametrize("bad", ["không phải json", "[1, 2]", '{"root_cause": "a", "fault_type": "oom"}'])
def test_parse_run_rejects_invalid(bad):
    with pytest.raises(ValueError):
        parse_run(bad)


# ---------------- diagnose() với LLM giả ----------------
async def test_llm_conclusion_grounded_in_two_sources_is_medium_with_recommendation():
    llm = ScriptedLLM(good_answer)
    res = await run_diag(llm, mode="live")  # G3-15: chỉ live mới gợi ý khắc phục; replay dừng sau kết luận
    assert res.confidence == "medium" and res.uncertain_reason is None
    assert res.root_cause == ROOT_CAUSE and res.fault_type == "mem"
    assert res.propagation_path == EXPECTED_PATH
    assert {e.source for e in res.evidence} >= {"metrics", "logs"}
    assert res.recommendation and res.recommendation.action == "rollout_restart"
    assert res.cost_usd == pytest.approx(0.01) and res.runs[0].iterations == 1
    prompt = llm.calls[0][1]["content"]
    assert "Top-5" in prompt and ROOT_CAUSE in prompt and "{{" not in prompt


async def test_invalid_json_is_retried_once_with_the_error():
    llm = ScriptedLLM(lambda m: "xin lỗi, đây là kết quả", good_answer)
    res = await run_diag(llm)
    assert res.confidence == "medium" and res.runs[0].iterations == 2
    assert res.cost_usd == pytest.approx(0.02)
    assert "JSON không hợp lệ" in llm.calls[1][-1]["content"]


async def test_llm_failing_twice_hands_over_to_sre_and_still_counts_cost():
    llm = ScriptedLLM(lambda m: "???", lambda m: "!!!")
    res = await run_diag(llm)
    assert res.confidence == "uncertain" and res.uncertain_reason == "error"
    assert res.recommendation is None and res.cost_usd == pytest.approx(0.02)
    assert res.top5  # vẫn trả top-5 cho SRE


async def test_fabricated_ids_are_dropped_and_one_source_is_not_enough():
    llm = ScriptedLLM(lambda m: good_answer(m, evidence_ids=ids_in_prompt(m, ROOT_CAUSE, ("metrics",)) + ["l-999"]))
    res = await run_diag(llm)
    assert res.confidence == "uncertain" and res.uncertain_reason == "insufficient_sources"
    assert "l-999" not in {e.id for e in res.evidence} and "l-999" in res.summary
    assert res.root_cause is None and res.recommendation is None  # uncertain → giao SRE, không gợi ý


async def test_evidence_about_unrelated_service_does_not_count_as_second_source():
    def answer(m):
        ids = ids_in_prompt(m, ROOT_CAUSE, ("metrics",)) + ids_in_prompt(m, "checkoutservice", ("logs",))
        assert len(ids) >= 2
        return good_answer(m, evidence_ids=ids, propagation_path=[ROOT_CAUSE])  # checkout không nằm trên path

    res = await run_diag(ScriptedLLM(answer))
    assert res.uncertain_reason == "insufficient_sources"


async def test_path_not_in_topology_is_uncertain():
    llm = ScriptedLLM(lambda m: good_answer(m, propagation_path=[ROOT_CAUSE, "productcatalogservice"]))
    res = await run_diag(llm)
    assert res.uncertain_reason == "path_invalid" and "productcatalogservice→paymentservice" in res.summary


async def test_llm_saying_it_cannot_conclude_is_uncertain():
    llm = ScriptedLLM(lambda m: json.dumps({"root_cause": None, "summary": "chưa đủ bằng chứng"}))
    res = await run_diag(llm)
    assert res.uncertain_reason == "insufficient_sources" and res.root_cause is None


async def test_budget_cap_forces_uncertain():
    res = await run_diag(ScriptedLLM(good_answer, cost=1.5))
    assert res.uncertain_reason == "budget_exceeded" and res.recommendation is None


async def test_timeout_forces_uncertain():
    async def slow(messages):
        await asyncio.sleep(5)

    res = await run_diag(slow, config=DiagnoseConfig(model="gpt-6-luna", timeout_s=0.2))
    assert res.uncertain_reason == "timeout"


async def test_recommendation_for_unknown_service_is_dropped():
    llm = ScriptedLLM(lambda m: good_answer(m, recommendation={"action": "rollout_restart", "target": "kube-dns", "replicas": None}))
    res = await run_diag(llm)
    assert res.confidence == "medium" and res.recommendation is None


async def test_mock_model_keeps_stub_without_llm():
    res = await diagnose(FakeDataSource(), incident_id="inc-t", mode="replay", config=DiagnoseConfig())
    assert res.uncertain_reason == "not_implemented"


# ---------------- verifier / topology ----------------
def test_known_online_boutique_edges_fill_gaps_for_live():
    graph = build_service_graph([])  # trace không thấy gì
    full = with_known_edges(graph)
    assert full.has_edge("checkoutservice", "paymentservice") and full.has_edge("cartservice", "redis-cart")
    assert all(e.static for e in full.edges.values())
    assert not graph.edges  # không sửa graph gốc


def test_decide_confidence_three_runs():
    ok = RunResult(root_cause="a", ranking=["a"], propagation_path=["a"])
    other = RunResult(root_cause="b", ranking=["b"], propagation_path=["b"])
    graph = with_known_edges(build_service_graph([]))
    led = EvidenceLedger()
    ids = [led.add("metrics", "x", service="a").id, led.add("logs", "y", service="a").id,
           led.add("metrics", "x", service="b").id, led.add("logs", "y", service="b").id]
    ok, other = ok.model_copy(update={"evidence_ids": ids[:2]}), other.model_copy(update={"evidence_ids": ids[2:]})
    rep = lambda r: check_grounding(r, led, graph)  # noqa: E731
    # "a"/"b" không có trong graph nhưng có evidence riêng → path 1 phần tử hợp lệ
    assert decide_confidence([ok] * 3, [rep(ok)] * 3) == ("high", None)
    assert decide_confidence([ok, ok, other], [rep(ok), rep(ok), rep(other)]) == ("medium", None)
    assert decide_confidence([ok, other, RunResult()], [rep(ok), rep(other), rep(RunResult())]) == ("uncertain", "no_consensus")


# ---------------- G4-11: prompt taxonomy loại lỗi + gợi ý thống kê ----------------
def test_render_context_includes_hint_and_cpu():
    """Dòng CPU thô và dòng gợi ý thống kê đi qua ledger nguyên vẹn tới context LLM (không thêm trường vào Suspect)."""
    from src.agents.collect import CollectReport
    from src.agents.diagnose import InvestigationContext
    from src.agents.investigator import render_context

    ds = FakeDataSource()
    w = ds.window()
    graph = build_service_graph(ds.topology(w))
    top5 = rank_suspects(ds, w, graph=graph)
    ledger = EvidenceLedger()
    cpu = ledger.add("metrics", f"{ROOT_CAUSE} CPU: nền 0.10 → gần đây 0.32 (×3.2), hiện tại 0.35, đỉnh 0.40 "
                     "lúc 10:05:00 [bất thường]", service=ROOT_CAUSE)
    hint = ledger.add("metrics", f"Gợi ý thống kê loại lỗi cho {ROOT_CAUSE}: cpu (cpu ×3.2) — chỉ là gợi ý, "
                      "kiểm với bằng chứng khác", service=ROOT_CAUSE,
                      ref={"tool": "fault_hint", "fault": "cpu", "strengths": {"cpu": 3.2}})
    ctx = InvestigationContext(ds=ds, window=w, graph=graph, top5=top5, ledger=ledger, alerts=[], config=LLM)
    out = render_context(ctx, CollectReport())
    assert f"[{cpu.id}]" in out and f"[{hint.id}]" in out
    assert "CPU: nền 0.10 → gần đây 0.32 (×3.2)" in out
    assert f"Gợi ý thống kê loại lỗi cho {ROOT_CAUSE}: cpu" in out


_G4_11_BLOCK = re.compile(r"<!-- G4-11 -->(.*?)<!-- /G4-11 -->", re.S)
# Toàn bộ service Online Boutique (src/evidence/known_topology.py) trừ các tên đã có trong prompt trước G4-11.
_OB_ALLOWED = {"cartservice", "adservice", "shippingservice", "redis-cart", "paymentservice", "currencyservice", "frontend"}
_OB_ALL = {"frontend", "adservice", "cartservice", "checkoutservice", "currencyservice", "productcatalogservice",
           "recommendationservice", "shippingservice", "emailservice", "paymentservice", "redis-cart",
           "loadgenerator"}
_DENY = ["re2-ob-", "re1-", "re2-ss", "re2-ob", "rcaeval", *sorted(_OB_ALL - _OB_ALLOWED)]


def test_prompt_diff_has_no_case_specifics():
    """Phần prompt G4-11 chỉ là taxonomy chung: không id / tên tập case, không tên service mới của Online Boutique."""
    from src.agents.prompts import load_prompt

    blocks = _G4_11_BLOCK.findall(load_prompt("rca_mvp.md"))
    assert blocks, "thiếu khối <!-- G4-11 --> trong prompts/rca_mvp.md"
    for block in blocks:
        low = block.lower()
        assert "gợi ý thống kê loại lỗi" in low
        leaked = [w for w in _DENY if w in low]
        assert not leaked, f"khối G4-11 lộ chi tiết case / service: {leaked}"
