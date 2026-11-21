"""G3-11: kiểm cấu trúc RCAEval sau khi tải (scripts/inspect_rcaeval.py)."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("inspect_rcaeval", ROOT / "scripts/inspect_rcaeval.py")
ir = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ir)

FAULTS = ("cpu", "mem", "disk", "delay", "loss", "socket")


def _grid(skip=None):
    return [
        {"service": s, "fault": f, "repetition": r}
        for s in ("a", "b", "c", "d", "e")
        for f in FAULTS
        for r in (1, 2, 3)
        if (s, f, r) != skip
    ]


def test_full_grid_has_no_problem():
    assert ir.check_re2_grid(_grid()) == []


def test_missing_repetition_reported():
    problems = ir.check_re2_grid(_grid(skip=("a", "cpu", 3)))
    assert any("a" in p and "cpu" in p for p in problems)


def test_wrong_service_count_reported():
    rows = [r for r in _grid() if r["service"] != "e"]
    assert any("service" in p for p in ir.check_re2_grid(rows))


@pytest.mark.parametrize(
    "row",
    [
        {"case_id": "re2-ob-0001", "dataset": "re2-ob", "root_cause_service": "cartservice", "fault": "cpu",
         "repetition": 2},
        {"case_id": "re2-ob-0001", "service": "cartservice", "fault_type": "cpu", "rep": "2"},
        {"case_id": "re2-ob-0001", "source": "data/RE2/RE2-OB/cartservice_cpu/2"},
        {"case_id": "re2-ob-0001", "root_cause": "cartservice_cpu", "fault": "cpu", "repetition": 2},
    ],
)
def test_normalize_answer_accepts_known_shapes(row):
    assert ir.normalize_answer(row) == {
        "case_id": "re2-ob-0001", "dataset": "re2-ob", "service": "cartservice", "fault": "cpu", "repetition": 2,
    }


def test_normalize_answer_unknown_shape_names_keys():
    with pytest.raises(KeyError, match="foo"):
        ir.normalize_answer({"case_id": "re2-ob-0001", "foo": 1})
