"""G3-11: đề mù RCAEval (scripts/blind_export.py) — alert_time thay inject_time, đáp án tách riêng."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("blind_export", ROOT / "scripts/blind_export.py")
be = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(be)

ANSWERS = [
    {"case_id": "re2-ob-0001", "dataset": "re2-ob", "root_cause_service": "checkoutservice", "fault": "cpu",
     "repetition": 1},
    {"case_id": "re2-ob-0002", "dataset": "re2-ob", "root_cause_service": "cartservice", "fault": "delay",
     "repetition": 1},
]


def make_staging(tmp_path: Path) -> Path:
    """Giống output `rcaeval-agent export`: <staging>/re2-ob/{manifest.json,cases/<id>/...} + re2-ob.answers.jsonl."""
    staging = tmp_path / "staging"
    ds = staging / "re2-ob"
    for i, ans in enumerate(ANSWERS):
        case = ds / "cases" / ans["case_id"]
        case.mkdir(parents=True)
        (case / "task.json").write_text(json.dumps({
            "case_id": ans["case_id"], "dataset": "re2-ob", "system": "online-boutique",
            "files": ["metrics.csv", "logs.csv"],
            "candidate_services": ["cartservice", "checkoutservice", "frontend"],
            "candidate_indicators": ["cartservice_cpu", "checkoutservice_cpu", "frontend_latency"],
            "answer_format": "ranks: list of <service> or <service>_<indicator>",
            "inject_time": 1705312345 + i,
            "standard_window": {"start": 1705311745 + i, "end": 1705312945 + i},
        }), encoding="utf-8")
        (case / "metrics.csv").write_text("time,cartservice_cpu\n1,0.1\n", encoding="utf-8")
        (case / "logs.csv").write_text("timestamp,container_name,message\n1,cartservice,ok\n", encoding="utf-8")
    (ds / "manifest.json").write_text(json.dumps({
        "dataset": "re2-ob", "n_cases": 2, "case_ids": [a["case_id"] for a in ANSWERS],
    }), encoding="utf-8")
    (staging / "re2-ob.answers.jsonl").write_text("".join(json.dumps(a) + "\n" for a in ANSWERS), encoding="utf-8")
    return staging


def _export(tmp_path: Path) -> tuple[int, Path]:
    staging = make_staging(tmp_path)
    out = tmp_path / "out"
    n = be.export_dataset(staging / "re2-ob", staging / "re2-ob.answers.jsonl", out)
    return n, out


def test_blind_task_renames_inject_time():
    out = be.blind_task({"case_id": "re2-ob-0001", "inject_time": 1705312345, "files": []})
    assert out["alert_time"] == 1705312345 and "inject_time" not in out


def test_blind_task_drops_forbidden_keys():
    out = be.blind_task({"case_id": "x", "inject_time": 1, "root_cause": "cartservice", "fault": "cpu"})
    assert not be.FORBIDDEN_KEYS & set(out)


REAL_TASK_1_12 = {  # bộ khóa task.json thật của rcaeval-agent export 1.12.0 (inspect trên k3s-docker, 20/11)
    "answer_format": {"ranks": "list"}, "candidate_indicators": ["cartservice_cpu"],
    "candidate_services": ["cartservice", "frontend"], "case_id": "re2-ob-0001", "dataset": "re2-ob",
    "files": ["metrics.csv"], "inject_time": 1705312345, "schema_version": 1,
    "standard_window": {"before": 600, "after": 300}, "system": "online-boutique",
}


def test_blind_task_keeps_real_keys_except_inject_time():
    out = be.blind_task(REAL_TASK_1_12)
    assert set(out) == (set(REAL_TASK_1_12) - {"inject_time"}) | {"alert_time"}


def test_blind_task_drops_unknown_key():
    out = be.blind_task(REAL_TASK_1_12 | {"ground_truth": "cartservice_cpu", "root_cause_hint": "cart"})
    assert "ground_truth" not in out and "root_cause_hint" not in out


def test_export_drops_unknown_manifest_key(tmp_path, capsys):
    staging = make_staging(tmp_path)
    (staging / "re2-ob/manifest.json").write_text(json.dumps({"system": "online-boutique", "n_by_fault": {"cpu": 1}}),
                                                  encoding="utf-8")
    be.export_dataset(staging / "re2-ob", staging / "re2-ob.answers.jsonl", tmp_path / "out")
    manifest = json.loads((tmp_path / "out/blind/re2-ob/manifest.json").read_text())
    assert "n_by_fault" not in manifest and manifest["system"] == "online-boutique"
    assert "manifest.n_by_fault" in capsys.readouterr().err


def test_blind_task_without_inject_time_fails():
    import pytest

    with pytest.raises(ValueError, match="inject_time"):
        be.blind_task({"case_id": "x"})


def test_export_writes_answers_outside_blind(tmp_path):
    n, out = _export(tmp_path)
    assert n == 2
    answers = [json.loads(line) for line in (out / "answers/re2-ob.jsonl").read_text().splitlines()]
    assert answers[0] == {"case_id": "re2-ob-0001", "dataset": "re2-ob", "service": "checkoutservice",
                          "fault": "cpu", "repetition": 1}
    assert not any("answers" in p.name for p in (out / "blind").rglob("*"))


def test_export_keeps_telemetry_and_alert_time(tmp_path):
    _, out = _export(tmp_path)
    case = out / "blind/re2-ob/cases/re2-ob-0002"
    task = json.loads((case / "task.json").read_text())
    assert task["alert_time"] == 1705312346
    assert (case / "metrics.csv").read_text().startswith("time,")
    manifest = json.loads((out / "blind/re2-ob/manifest.json").read_text())
    assert manifest["case_ids"] == ["re2-ob-0001", "re2-ob-0002"] and manifest["rcaeval"] == be.RCAEVAL_VERSION


def test_no_inject_time_string_anywhere(tmp_path):
    _, out = _export(tmp_path)
    for p in (out / "blind").rglob("*.json"):
        assert "inject_time" not in p.read_text()


def test_export_has_no_leak(tmp_path):
    _, out = _export(tmp_path)
    answers = [json.loads(line) for line in (out / "answers/re2-ob.jsonl").read_text().splitlines()]
    assert be.leak_problems(out / "blind/re2-ob", answers) == []


def test_leak_problems_flags_answer_in_path(tmp_path):
    bad = tmp_path / "bad"
    (bad / "cases/checkoutservice_cpu_1").mkdir(parents=True)
    problems = be.leak_problems(bad, [{"service": "checkoutservice", "fault": "cpu"}])
    assert any("checkoutservice_cpu" in p for p in problems)


def test_leak_problems_flags_answer_in_metadata(tmp_path):
    bad = tmp_path / "bad"
    (bad / "cases/x").mkdir(parents=True)
    (bad / "cases/x/task.json").write_text(json.dumps({"case_id": "x", "note": "cartservice_delay"}))
    problems = be.leak_problems(bad, [{"service": "cartservice", "fault": "delay"}])
    assert any("cartservice_delay" in p for p in problems)


def test_leak_problems_flags_forbidden_key(tmp_path):
    bad = tmp_path / "bad"
    (bad / "cases/x").mkdir(parents=True)
    (bad / "cases/x/task.json").write_text(json.dumps({"case_id": "x", "meta": {"root_cause": "?"}}))
    assert any("root_cause" in p for p in be.leak_problems(bad, []))


def test_answers_and_cases_must_match(tmp_path):
    import pytest

    staging = make_staging(tmp_path)
    with (staging / "re2-ob.answers.jsonl").open("a") as f:
        f.write(json.dumps({**ANSWERS[0], "case_id": "re2-ob-0099"}) + "\n")
    with pytest.raises(ValueError, match="re2-ob-0099"):
        be.export_dataset(staging / "re2-ob", staging / "re2-ob.answers.jsonl", tmp_path / "out")


def test_subdirectory_in_case_is_rejected(tmp_path):
    import pytest

    staging = make_staging(tmp_path)
    (staging / "re2-ob/cases/re2-ob-0001/extra").mkdir()
    with pytest.raises(ValueError, match="extra"):
        be.export_dataset(staging / "re2-ob", staging / "re2-ob.answers.jsonl", tmp_path / "out")
    assert not (tmp_path / "out/blind/.tmp-re2-ob").exists()


def test_export_is_idempotent(tmp_path):
    staging = make_staging(tmp_path)
    out = tmp_path / "out"
    for _ in range(2):
        be.export_dataset(staging / "re2-ob", staging / "re2-ob.answers.jsonl", out)
    assert len((out / "answers/re2-ob.jsonl").read_text().splitlines()) == 2
    assert len(list((out / "blind/re2-ob/cases").iterdir())) == 2
    assert not list((out / "blind").glob(".tmp-*"))
