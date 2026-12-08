"""G6-21: eval/bench/run_heldout.py — script chạy cả lượt tập giữ kín (thứ tự, dừng khi lỗi, nhật ký)."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval/bench"))
import run_heldout  # noqa: E402


def test_plan_order_baselines_first_noa_only_generalization():
    steps = run_heldout.plan()
    test = [m for s, m in steps if s == "test"]
    gen = [m for s, m in steps if s == "generalization"]
    assert test == ["baro", "baro-rcaeval", "mmbaro", "reference-agent", "agent", "agent-single", "agent-norag"]
    assert gen == ["baro", "baro-rcaeval", "mmbaro", "reference-agent", "agent", "agent-single", "agent-noA"]
    assert [s for s, _ in steps] == ["test"] * 7 + ["generalization"] * 7
    assert "agent-norag" not in [m for _, m in run_heldout.plan(norag_splits=())]


def test_env_snapshot_hides_secrets():
    snap = run_heldout.env_snapshot({"OPENAI_API_KEY": "sk-x", "DATABASE_URL": "postgres://u:p@h/db",
                                     "LANGFUSE_SECRET_KEY": "s", "DIAGNOSE_REACT_HINT_RULE": "false",
                                     "HOME": "/home/x", "RAG_ENABLED": ""})
    assert snap == {"DATABASE_URL": "set", "DIAGNOSE_REACT_HINT_RULE": "false", "LANGFUSE_SECRET_KEY": "set",
                    "OPENAI_API_KEY": "set"}


def _fake(monkeypatch, tmp_path, rcs):
    calls = []

    def step(cmd, log_path, env):
        calls.append(cmd)
        log_path.write_text("ok\n", encoding="utf-8")
        return rcs.get((cmd[cmd.index("--split") + 1], cmd[cmd.index("--method") + 1]), 0)
    monkeypatch.setattr(run_heldout, "run_step", step)
    monkeypatch.setattr(run_heldout, "other_runs", lambda: [])
    monkeypatch.setattr(run_heldout, "git_info", lambda: {"sha": "abc", "tag": "v9.9.9", "describe": "v9.9.9",
                                                          "git_hash": "abc"})
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    out, logs = tmp_path / "pred", tmp_path / "logs"
    return calls, ["--out", str(out), "--log-dir", str(logs)], out, logs


def test_runs_all_steps_in_order_with_confirm_and_budget(tmp_path, monkeypatch):
    calls, args, _, logs = _fake(monkeypatch, tmp_path, {})
    assert run_heldout.main([*args, "--budget", "agent=1.5"]) == 0
    assert [(c[c.index("--split") + 1], c[c.index("--method") + 1]) for c in calls] == run_heldout.plan()
    assert all("--confirm-test" in c and c[0] == sys.executable for c in calls)
    agent_cmd = next(c for c in calls if c[c.index("--method") + 1] == "agent")
    assert agent_cmd[agent_cmd.index("--budget-usd-total") + 1] == "1.5"
    j = json.loads(next(logs.glob("*.json")).read_text(encoding="utf-8"))
    assert j["status"] == "ok" and j["git"]["tag"] == "v9.9.9" and j["env"]["OPENAI_API_KEY"] == "set"
    assert "sk-test" not in json.dumps(j)
    assert all(s["rc"] == 0 and s["started"] and s["finished"] for s in j["steps"])


def test_stops_whole_run_on_env_error(tmp_path, monkeypatch):
    calls, args, _, logs = _fake(monkeypatch, tmp_path, {("test", "reference-agent"): 3})
    assert run_heldout.main(args) == 3
    assert len(calls) == 4  # 3 baseline + reference-agent, không chạy tiếp
    j = json.loads(next(logs.glob("*.json")).read_text(encoding="utf-8"))
    assert j["status"].startswith("stopped: test/reference-agent")


def test_refuses_when_step_done_unless_skip_done(tmp_path, monkeypatch):
    calls, args, out, _ = _fake(monkeypatch, tmp_path, {})
    out.mkdir()
    summary = {"split": "test", "method": "baro", "created": "20261210T000000", "limit": None, "stopped": None,
               "predictions": "test-baro-20261210T000000.jsonl", "git": "abc"}
    (out / "test-baro-20261210T000000.summary.json").write_text(json.dumps(summary), encoding="utf-8")
    assert run_heldout.main(args) == 2 and calls == []
    assert run_heldout.main([*args, "--skip-done"]) == 0
    assert ("test", "baro") not in [(c[c.index("--split") + 1], c[c.index("--method") + 1]) for c in calls]


def test_refuses_dirty_tree_missing_key_and_busy(tmp_path, monkeypatch):
    calls, args, _, _ = _fake(monkeypatch, tmp_path, {})
    monkeypatch.setattr(run_heldout, "git_info", lambda: {"sha": "abc", "tag": None, "describe": "abc-dirty",
                                                          "git_hash": "abc-dirty"})
    assert run_heldout.main(args) == 2
    monkeypatch.setattr(run_heldout, "git_info", lambda: {"sha": "abc", "tag": None, "describe": "abc",
                                                          "git_hash": "abc"})
    monkeypatch.delenv("OPENAI_API_KEY")
    assert run_heldout.main(args) == 2
    assert run_heldout.main([*args, "--dry-run"]) == 0  # dry-run không cần key
    monkeypatch.setattr(run_heldout, "other_runs", lambda: ["123 python run_bench.py"])
    assert run_heldout.main([*args, "--dry-run"]) == 2
    assert calls == []
