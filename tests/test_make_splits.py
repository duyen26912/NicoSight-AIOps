"""MVP-23: file chia tập RCAEval (scripts/make_splits.py). Dữ liệu tổng hợp, không dùng case thật."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("make_splits", ROOT / "scripts/make_splits.py")
ms = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ms)

RE2_FAULTS = ("cpu", "mem", "disk", "delay", "loss", "socket")


def _rows(ds: str, services, faults, reps) -> list[dict]:
    rows, i = [], 0
    for s in services:
        for f in faults:
            for r in reps:
                i += 1
                rows.append({"case_id": f"{ds}-{i:04d}", "dataset": ds, "service": s, "fault": f, "repetition": r})
    return rows


def fake_answers() -> dict[str, list[dict]]:
    """Cùng kích thước bộ thật: 125 / 90 / 90 / 90 / 30."""
    return {
        "re1-ob": _rows("re1-ob", [f"s{i}" for i in range(5)], ("cpu", "mem", "disk", "delay", "loss"), range(1, 6)),
        "re2-ss": _rows("re2-ss", [f"s{i}" for i in range(5)], RE2_FAULTS, (1, 2, 3)),
        "re2-ob": _rows("re2-ob", [f"s{i}" for i in range(5)], RE2_FAULTS, (1, 2, 3)),
        "re2-tt": _rows("re2-tt", [f"t{i}" for i in range(5)], RE2_FAULTS, (1, 2, 3)),
        "re3-ob": _rows("re3-ob", [f"s{i}" for i in range(10)], ("f1", "f2", "f3"), (1,)),
    }


def _pairs(ids: list[str], answers: dict[str, list[dict]]) -> set[tuple[str, str]]:
    by_id = {a["case_id"]: a for rows in answers.values() for a in rows}
    return {(by_id[i]["service"], by_id[i]["fault"]) for i in ids}


def test_counts_match_prd():
    s = ms.build_splits(fake_answers())
    assert s["counts"] == {"train": 215, "dev": 30, "test": 60, "generalization": 120}


def test_split_sources():
    s = ms.build_splits(fake_answers())["splits"]
    assert {i.rsplit("-", 1)[0] for i in s["train"]} == {"re1-ob", "re2-ss"}
    assert {i.rsplit("-", 1)[0] for i in s["dev"] + s["test"]} == {"re2-ob"}
    assert {i.rsplit("-", 1)[0] for i in s["generalization"]} == {"re2-tt", "re3-ob"}


def test_dev_is_repetition_1_and_covers_same_30_pairs_as_test():
    answers = fake_answers()
    s = ms.build_splits(answers)["splits"]
    by_id = {a["case_id"]: a for a in answers["re2-ob"]}
    assert {by_id[i]["repetition"] for i in s["dev"]} == {1}
    assert {by_id[i]["repetition"] for i in s["test"]} == {2, 3}
    assert _pairs(s["dev"], answers) == _pairs(s["test"], answers) and len(_pairs(s["dev"], answers)) == 30


def test_splits_disjoint_and_sorted():
    s = ms.build_splits(fake_answers())["splits"]
    ids = [i for v in s.values() for i in v]
    assert len(ids) == len(set(ids)) == 425
    assert all(v == sorted(v) for v in s.values())


def test_wrong_count_names_split():
    answers = fake_answers()
    answers["re2-ob"] = [a for a in answers["re2-ob"] if not (a["service"] == "s0" and a["fault"] == "cpu"
                                                                and a["repetition"] == 1)]
    with pytest.raises(ValueError, match="dev"):
        ms.build_splits(answers)


def test_missing_dataset_raises():
    answers = fake_answers()
    del answers["re3-ob"]
    with pytest.raises(ValueError, match="re3-ob"):
        ms.build_splits(answers)


def test_duplicate_case_id_raises():
    answers = fake_answers()
    answers["re2-tt"][0] = dict(answers["re2-tt"][0], case_id=answers["re2-ob"][0]["case_id"])
    with pytest.raises(ValueError, match="trùng"):
        ms.build_splits(answers)


def test_pair_imbalance_raises():
    # đổi nhãn 1 case rep 3 từ (s0, mem) sang (s0, cpu): số đếm và tập cặp vẫn đúng, nhưng (s0, cpu) có 3 test
    answers = fake_answers()
    for a in answers["re2-ob"]:
        if (a["service"], a["fault"], a["repetition"]) == ("s0", "mem", 3):
            a["fault"] = "cpu"
    with pytest.raises(ValueError, match="cặp lệch"):
        ms.build_splits(answers)


def _manifest_text(fill: str = "a", skip: str | None = None) -> str:
    lines = ["# rcaeval==1.12.0 · zenodo:14590730"]
    lines += [f"{fill * 64}  {z}" for z in ms.ZIPS if z != skip]
    return "\n".join(lines) + "\n"


def test_read_manifest_skips_comments(tmp_path):
    m = tmp_path / "MANIFEST"
    m.write_text(_manifest_text(), encoding="utf-8")
    assert ms.read_manifest(m) == {z: "a" * 64 for z in ms.ZIPS}


@pytest.mark.parametrize("text", [_manifest_text(skip="RE3-OB.zip"), "rác\n", _manifest_text().replace("a" * 64, "abc", 1)])
def test_read_manifest_rejects_missing_or_bad_hash(tmp_path, text):
    m = tmp_path / "MANIFEST"
    m.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="sha256"):
        ms.read_manifest(m)


def _write_answers(tmp_path: Path) -> Path:
    d = tmp_path / "answers"
    d.mkdir()
    for ds, rows in fake_answers().items():
        (d / f"{ds}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return d


def _cli(tmp_path: Path, *extra: str) -> int:
    m = tmp_path / "MANIFEST"
    if not m.exists():
        m.write_text(_manifest_text(), encoding="utf-8")
    answers = tmp_path / "answers" if (tmp_path / "answers").exists() else _write_answers(tmp_path)
    return ms.main(["--answers", str(answers), "--manifest", str(m), "--out", str(tmp_path / "rcaeval.json"), *extra])


@pytest.mark.parametrize("patch", [{"dataset": "re2-ob"}, {"case_id": "re2-ss-0001"}, {"repetition": None},
                                   {"_drop": "service"}])
def test_cli_rejects_bad_answer_row(tmp_path, capsys, patch):
    d = _write_answers(tmp_path)
    rows = fake_answers()["re2-tt"]
    row = dict(rows[0], **{k: v for k, v in patch.items() if k != "_drop"})
    if "_drop" in patch:
        row.pop(patch["_drop"])
    rows[0] = row
    (d / "re2-tt.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    assert _cli(tmp_path) == 1
    assert "re2-tt.jsonl dòng 1" in capsys.readouterr().err
    assert not (tmp_path / "rcaeval.json").exists()


def test_cli_writes_file_with_hashes(tmp_path):
    assert _cli(tmp_path) == 0
    doc = json.loads((tmp_path / "rcaeval.json").read_text(encoding="utf-8"))
    assert doc["dataset_sha256"] == {z: "a" * 64 for z in ms.ZIPS}
    assert set(doc["answers_sha256"]) == {"re1-ob", "re2-ob", "re2-ss", "re2-tt", "re3-ob"}
    assert doc["splits"]["dev"] and doc["rcaeval"] == ms.RCAEVAL_VERSION


def test_cli_rerun_is_identical(tmp_path):
    assert _cli(tmp_path) == 0
    first = (tmp_path / "rcaeval.json").read_bytes()
    assert _cli(tmp_path) == 0
    assert (tmp_path / "rcaeval.json").read_bytes() == first


def test_cli_refuses_to_change_existing_file(tmp_path):
    assert _cli(tmp_path) == 0
    (tmp_path / "MANIFEST").write_text(_manifest_text(fill="b"), encoding="utf-8")
    before = (tmp_path / "rcaeval.json").read_bytes()
    assert _cli(tmp_path) == 1
    assert (tmp_path / "rcaeval.json").read_bytes() == before
    assert _cli(tmp_path, "--force") == 0
