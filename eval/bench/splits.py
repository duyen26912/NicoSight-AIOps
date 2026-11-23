"""Đọc file chia tập và đáp án RCAEval cho bench (G3-16). Chỉ eval/bench được đọc data/rcaeval/answers/.

- `eval/splits/rcaeval.json` (MVP-23): {"splits": {"train": [...], "dev": [...], "test": [...], "generalization": [...]}}
- `data/rcaeval/answers/<ds>.jsonl` (G3-11): {case_id, dataset, service, fault, repetition}
- đề mù: `data/rcaeval/blind/<ds>/cases/<case_id>/` (task.json có alert_time)
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPLITS = ROOT / "eval/splits/rcaeval.json"
ANSWERS = ROOT / "data/rcaeval/answers"
BLIND = ROOT / "data/rcaeval/blind"
SPLIT_NAMES = ("train", "dev", "test", "generalization")


def load_split(name: str, path: Path = SPLITS) -> list[str]:
    if name not in SPLIT_NAMES:
        raise ValueError(f"split không hợp lệ: {name} (chọn {SPLIT_NAMES})")
    if not path.exists():
        raise FileNotFoundError(f"chưa có {path}: chạy scripts/make_splits.py (MVP-23) trước")
    return list(json.loads(path.read_text(encoding="utf-8"))["splits"][name])


def load_answers(directory: Path = ANSWERS, case_ids: list[str] | None = None) -> dict[str, dict]:
    """{case_id: đáp án}. Có `case_ids` thì chỉ giữ các case đó và báo lỗi nếu thiếu."""
    answers: dict[str, dict] = {}
    for f in sorted(directory.glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                a = json.loads(line)
                answers[a["case_id"]] = a
    if case_ids is None:
        return answers
    missing = [c for c in case_ids if c not in answers]
    if missing:
        raise KeyError(f"{len(missing)} case không có đáp án trong {directory}, vd. {missing[:3]}")
    return {c: answers[c] for c in case_ids}


def case_dir(answer: dict, blind: Path = BLIND) -> Path:
    return blind / answer["dataset"] / "cases" / answer["case_id"]
