"""G3-17: eval/bench/agent.py — method `agent` (diagnose replay) và đường chạy run_bench --method agent.

Không gọi LLM thật: investigator giả qua `agent.INVESTIGATOR` hoặc `DiagnoseConfig(model="mock")`.
"""

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval/bench"))
import agent  # noqa: E402
import run_bench  # noqa: E402

from src.agents.diagnose import DiagnoseConfig, InvestigationContext  # noqa: E402
from src.models.rca import RCAResult, RunResult  # noqa: E402
from tests.fixtures.rcaeval_case import CASE_ID, make_case  # noqa: E402
from tests.fixtures.rcaeval_case import ROOT as ROOT_CAUSE  # noqa: E402


def _confident():
    async def inv(ctx: InvestigationContext) -> RunResult:
        log = ctx.ledger.add("logs", "redis timeout", service=ROOT_CAUSE)
        met = ctx.ledger.add("metrics", "cpu 95% [bất thường]", service=ROOT_CAUSE, ref={"tool": "metrics.resources"})
        # m-1 = dòng xếp hạng thống kê: không tính vào 2 nguồn (G6-17), cần thêm một quan sát metric thật
        return RunResult(ranking=[ROOT_CAUSE, "checkoutservice"], root_cause=ROOT_CAUSE, fault_type="cpu",
                         propagation_path=[ROOT_CAUSE, "checkoutservice", "frontend"],
                         evidence_ids=["m-1", met.id, log.id], cost_usd=0.002)
    return inv


def test_agent_method_ranks_root_with_indicator(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "INVESTIGATOR", _confident())
    res = agent.make_method(split="dev", config=DiagnoseConfig())(make_case(tmp_path))
    assert res.ranks[0] == f"{ROOT_CAUSE}_cpu" and res.extra["valid"] is True
    rca = RCAResult.model_validate(res.raw)
    assert rca.mode == "replay" and rca.recommendation is None and rca.incident_id == CASE_ID
    assert {"cost_usd", "elapsed_s", "trace_id", "uncertain_reason", "model"} <= set(res.extra)
    assert "trace_url" not in res.extra and "trace_url" in res.raw


def test_agent_timeout_is_invalid(tmp_path, monkeypatch):
    async def slow(ctx):
        await asyncio.sleep(1)
    monkeypatch.setattr(agent, "INVESTIGATOR", slow)
    res = agent.make_method(split="dev", config=DiagnoseConfig(timeout_s=0.01))(make_case(tmp_path))
    assert res.raw["uncertain_reason"] == "timeout" and res.raw["ranking"]  # diagnose trả ranking BARO dự phòng
    assert res.ranks == [] and res.extra["valid"] is False                  # … nhưng không chấm cho agent


def test_agent_investigator_error_is_invalid(tmp_path, monkeypatch):
    async def boom(ctx):
        raise RuntimeError("LiteLLM 500")
    monkeypatch.setattr(agent, "INVESTIGATOR", boom)
    res = agent.make_method(split="dev", config=DiagnoseConfig())(make_case(tmp_path))
    assert res.ranks == [] and res.extra["uncertain_reason"] == "error"


def test_agent_passes_split_and_replay_mode(tmp_path, monkeypatch):
    seen = {}
    import src.agents.diagnose as d
    real = d.diagnose

    async def spy(ds, **kw):
        seen.update(kw)
        return await real(ds, **kw)
    monkeypatch.setattr(d, "diagnose", spy)
    agent.make_method(split="train", config=DiagnoseConfig(model="mock"))(make_case(tmp_path))
    assert seen["mode"] == "replay" and seen["split"] == "train" and seen["incident_id"] == CASE_ID


def _split_env(tmp_path):
    answers = tmp_path / "answers"
    answers.mkdir()
    (answers / "re2-ob.jsonl").write_text(json.dumps({"case_id": CASE_ID, "dataset": "re2-ob", "service": ROOT_CAUSE,
                                                      "fault": "cpu", "repetition": 1}) + "\n", encoding="utf-8")
    split = tmp_path / "rcaeval.json"
    split.write_text(json.dumps({"splits": {"dev": [CASE_ID]}}), encoding="utf-8")
    report, out = tmp_path / "report.md", tmp_path / "pred"
    report.write_text("# Report\n", encoding="utf-8")
    args = ["--split", "dev", "--method", "agent", "--splits", str(split), "--answers", str(answers),
            "--blind", str(tmp_path / "blind"), "--out", str(out), "--report", str(report)]
    return args, out, report


def test_run_bench_agent_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "INVESTIGATOR", _confident())
    # model khác "mock" để qua lớp chặn mock của main; INVESTIGATOR giả nên không gọi LLM
    monkeypatch.setattr(agent, "default_config", lambda method="agent": DiagnoseConfig(model="fake-model"))
    monkeypatch.setattr(agent, "require_knowledge", lambda config: None)
    flushed = []
    monkeypatch.setattr(agent, "flush", lambda: flushed.append(1))
    make_case(tmp_path)
    args, out, report = _split_env(tmp_path)
    rc = run_bench.main(args)
    assert rc == 0 and flushed == [1]
    s = json.loads(next(out.glob("dev-agent-*.summary.json")).read_text(encoding="utf-8"))
    assert s["agent"]["valid_outputs"] == 1 and s["service"]["ac@1"] == 1.0 and s["indicator"]["ac@1"] == 1.0
    assert json.loads(next(out.glob("dev-agent-*[0-9].jsonl")).read_text(encoding="utf-8"))["model"] == "fake-model"
    assert s["config"]["timeout_s"] == 150.0 and "rca_mvp.md" in s["prompts_sha256"]
    assert len(list(out.glob("dev-agent-*.rca.jsonl"))) == 1
    assert "| dev | agent | re2-ob | 1 |" in report.read_text(encoding="utf-8")


def test_run_bench_agent_refuses_mock_without_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "default_config", lambda method="agent": DiagnoseConfig(model="mock"))
    make_case(tmp_path)
    args, out, _ = _split_env(tmp_path)
    assert run_bench.main(args) == 3 and not out.exists()
    assert run_bench.main([*args, "--allow-mock"]) == 0


def test_run_bench_agent_bad_case_is_error_row(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "INVESTIGATOR", _confident())
    monkeypatch.setattr(agent, "default_config", lambda method="agent": DiagnoseConfig(model="fake-model"))
    monkeypatch.setattr(agent, "require_knowledge", lambda config: None)
    make_case(tmp_path, task_extra={"inject_time": 1})   # khóa lạ → ReplayDataSource.load từ chối
    args, out, _ = _split_env(tmp_path)
    assert run_bench.main(args) == 4                     # mọi case lỗi → mã 4, như baseline
    side = json.loads(next(out.glob("dev-agent-*.rca.jsonl")).read_text(encoding="utf-8").splitlines()[0])
    assert side["rca"] is None and side["error"]


def test_agent_norag_variant_turns_rag_off(monkeypatch):
    """G4-08: `agent-norag` = cùng agent, tắt RAG; tên method riêng để report giữ cả hai dòng."""
    assert agent.default_config("agent-norag").use_rag is False
    monkeypatch.setenv("RAG_ENABLED", "true")
    from src.config import get_settings

    get_settings.cache_clear()
    try:
        assert agent.default_config("agent").use_rag is True
    finally:
        get_settings.cache_clear()


def test_require_knowledge_refuses_rag_run_without_store(monkeypatch):
    """G4-10: RAG bật mà không có kho → SetupError, không chạy ra số giả. Mock / tắt RAG thì không kiểm."""
    import baselines
    import pytest

    monkeypatch.setenv("DATABASE_URL", "")
    from src.config import get_settings

    get_settings.cache_clear()
    try:
        with pytest.raises(baselines.SetupError, match="DATABASE_URL"):
            agent.require_knowledge(DiagnoseConfig(model="gpt-6-luna"))
        agent.require_knowledge(DiagnoseConfig(model="gpt-6-luna", use_rag=False))
        agent.require_knowledge(DiagnoseConfig(model="mock"))
    finally:
        get_settings.cache_clear()


def _seen_profile(seen: list):
    async def inv(ctx: InvestigationContext) -> RunResult:
        from src.agents.prompts import render_app_context

        seen.append(render_app_context("{{app_description}}"))
        return await _confident()(ctx)
    return inv


def test_agent_method_picks_profile_by_dataset(tmp_path, monkeypatch):
    """G6-19: case RE2-TT dùng profile `train-ticket`, RE2-OB giữ profile của process (Online Boutique)."""
    seen: list[str] = []
    monkeypatch.setattr(agent, "INVESTIGATOR", _seen_profile(seen))
    ob = make_case(tmp_path / "ob")
    tt = make_case(tmp_path / "tt", task_extra={"dataset": "re2-tt", "system": "train-ticket"})
    method = agent.make_method(split="dev", config=DiagnoseConfig())
    r_ob, r_tt = method(ob), method(tt)
    assert r_ob.extra["app_profile"] == "online-boutique" and "Online Boutique" in seen[0]
    assert r_tt.extra["app_profile"] == "train-ticket" and "Train Ticket" in seen[1]


def test_agent_single_and_noa_variants():
    """G6-21: cấu hình phụ có tên method riêng (khoá tập giữ kín kiểm theo (split, method))."""
    assert agent.default_config("agent-single").investigator == "single"
    assert agent.default_config("agent-noA").investigator == "react"
    assert agent.SETTINGS["agent-noA"] == {"diagnose_react_hint_rule": False}
    assert "agent" not in agent.SETTINGS


def test_agent_noa_turns_hint_rule_off_only_while_running(tmp_path, monkeypatch):
    from src.agents.react_investigator import _fault_hint_rule
    from src.config import get_settings

    seen = []

    async def inv(ctx):
        seen.append((get_settings().diagnose_react_hint_rule, _fault_hint_rule()))
        return await _confident()(ctx)
    monkeypatch.setattr(agent, "INVESTIGATOR", inv)
    before = get_settings().diagnose_react_hint_rule
    agent.make_method(split="dev", config=DiagnoseConfig(), settings=agent.SETTINGS["agent-noA"])(make_case(tmp_path))
    assert seen == [(False, "")]
    assert get_settings().diagnose_react_hint_rule == before  # trả lại sau case


def test_run_meta_records_hint_rule():
    cfg = DiagnoseConfig()
    assert agent.run_meta(cfg, agent.SETTINGS["agent-noA"])["diagnose_react_hint_rule"] is False
    meta = agent.run_meta(cfg)
    from src.config import get_settings

    assert meta["diagnose_react_hint_rule"] is get_settings().diagnose_react_hint_rule
    assert set(agent.SETTINGS_RECORDED) == set(meta["settings"])


def test_run_bench_agent_noa_summary_has_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "INVESTIGATOR", _confident())
    monkeypatch.setattr(agent, "default_config", lambda method="agent": DiagnoseConfig(model="fake-model"))
    monkeypatch.setattr(agent, "require_knowledge", lambda config: None)
    make_case(tmp_path)
    args, out, report = _split_env(tmp_path)
    args[args.index("agent")] = "agent-noA"
    assert run_bench.main(args) == 0
    s = json.loads(next(out.glob("dev-agent-noA-*.summary.json")).read_text(encoding="utf-8"))
    assert s["method"] == "agent-noA" and s["diagnose_react_hint_rule"] is False
    assert "| dev | agent-noA | re2-ob | 1 |" in report.read_text(encoding="utf-8")


def test_held_out_lock_is_per_exact_method(tmp_path):
    """`test-agent-noA-*` không được khoá method `agent` (và ngược lại)."""
    out = tmp_path / "pred"
    out.mkdir()
    (out / "test-agent-noA-20261210T010203.summary.json").write_text("{}", encoding="utf-8")
    assert run_bench.held_out_problem("test", "agent", out, confirm=True, limit=None) is None
    assert run_bench.held_out_problem("test", "agent-noA", out, confirm=True, limit=None)
    (out / "test-agent-20261210T010203-2.summary.json").write_text("{}", encoding="utf-8")
    assert run_bench.held_out_problem("test", "agent", out, confirm=True, limit=None)
    assert run_bench.held_out_problem("test", "agent-single", out, confirm=True, limit=None) is None
