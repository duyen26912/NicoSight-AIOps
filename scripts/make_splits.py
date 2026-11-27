"""Sinh eval/splits/rcaeval.json từ đáp án RCAEval (MVP-23, PRD §7.4). Chỉ dùng stdlib.

    python scripts/make_splits.py [--answers data/rcaeval/answers] [--manifest data/MANIFEST]
                                  [--out eval/splits/rcaeval.json] [--force]

Vào: `data/rcaeval/answers/<ds>.jsonl` do scripts/blind_export.py (G3-11) sinh, mỗi dòng
{case_id, dataset, service, fault, repetition}; `data/MANIFEST` (sha256 từng zip Zenodo).

Chia (PRD §7.4):
- train          = re1-ob + re2-ss                   (125 + 90 = 215)
- dev            = re2-ob, lần lặp 1                 (30)
- test           = re2-ob, lần lặp 2–3               (60; chỉ chạy 1 lần sau khi chốt agent)
- generalization = re2-tt + re3-ob                   (90 + 30 = 120)
Dev và Test phải cùng phủ đủ 30 cặp (service, fault). Số lệch PRD → lỗi, nêu tên tập.

Ra: JSON {version, rcaeval, dataset_sha256, answers_sha256, splits, counts}, mỗi danh sách là case_id đã sort.
Chạy lại cho ra đúng từng byte. File đã có mà nội dung mới khác → exit 1 (file split đã commit không được
lặng lẽ đổi); muốn ghi đè thì --force và ghi lý do vào JOURNAL.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RCAEVAL_VERSION = "1.12.0"
VERSION = 1
EXPECTED = {"train": 215, "dev": 30, "test": 60, "generalization": 120}
DATASETS = ("re1-ob", "re2-ob", "re2-ss", "re2-tt", "re3-ob")
ZIPS = ("RE1-OB.zip", "RE2-OB.zip", "RE2-SS.zip", "RE2-TT.zip", "RE3-OB.zip")
DEV_TEST_PAIRS = 30
_SHA256 = re.compile(r"[0-9a-f]{64}")


def build_splits(answers: dict[str, list[dict]]) -> dict:
    """answers: {dataset: [đáp án]} → {"splits": {...}, "counts": {...}}. Lệch PRD → ValueError."""
    missing = [ds for ds in DATASETS if not answers.get(ds)]
    if missing:
        raise ValueError(f"thiếu đáp án của bộ {missing}")
    ids = [a["case_id"] for ds in DATASETS for a in answers[ds]]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        raise ValueError(f"case_id trùng giữa các bộ: {dup[:3]}")

    re2ob = answers["re2-ob"]
    splits = {
        "train": [a["case_id"] for ds in ("re1-ob", "re2-ss") for a in answers[ds]],
        "dev": [a["case_id"] for a in re2ob if int(a["repetition"]) == 1],
        "test": [a["case_id"] for a in re2ob if int(a["repetition"]) in (2, 3)],
        "generalization": [a["case_id"] for ds in ("re2-tt", "re3-ob") for a in answers[ds]],
    }
    splits = {k: sorted(v) for k, v in splits.items()}
    counts = {k: len(v) for k, v in splits.items()}
    wrong = [f"{k}: {counts[k]} (cần {n})" for k, n in EXPECTED.items() if counts[k] != n]
    if wrong:
        raise ValueError("số case lệch PRD §7.4: " + "; ".join(wrong))

    by_id = {a["case_id"]: a for a in re2ob}
    dev = Counter((by_id[i]["service"], by_id[i]["fault"]) for i in splits["dev"])
    test = Counter((by_id[i]["service"], by_id[i]["fault"]) for i in splits["test"])
    bad = sorted(p for p in set(dev) | set(test) if dev[p] != 1 or test[p] != 2)
    if len(dev) != DEV_TEST_PAIRS or bad:
        raise ValueError(f"dev và test phải cùng phủ {DEV_TEST_PAIRS} cặp (service, fault), mỗi cặp 1 case dev + "
                         f"2 case test: dev có {len(dev)} cặp, cặp lệch {[(p, dev[p], test[p]) for p in bad[:3]]}")
    return {"splits": splits, "counts": counts}


def read_manifest(path: Path) -> dict[str, str]:
    """data/MANIFEST → {"<NAME>.zip": sha256} của 5 zip Zenodo; bỏ dòng chú thích `#`.

    Đây là hash file zip đã tải (ghim phiên bản dataset), không phải hash từng file dữ liệu sau giải nén.
    Thiếu zip hoặc hash không phải 64 ký tự hex → ValueError (file split phải ghim được dataset)."""
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) >= 2 and not line.lstrip().startswith("#"):
            out[parts[1]] = parts[0]
    wrong = [z for z in ZIPS if not _SHA256.fullmatch(out.get(z, ""))]
    if wrong:
        raise ValueError(f"{path}: thiếu hoặc sai sha256 của {wrong}")
    return {z: out[z] for z in ZIPS}


def _check_row(ds: str, n: int, row: dict) -> dict:
    """Một dòng answers/<ds>.jsonl → {case_id, service, fault, repetition}; dòng sai → ValueError nêu bộ + dòng."""
    where = f"answers/{ds}.jsonl dòng {n}"
    try:
        case_id, service, fault = str(row["case_id"]), str(row["service"]), str(row["fault"])
        rep = int(row["repetition"])
    except (KeyError, TypeError, ValueError) as e:
        raise ValueError(f"{where}: thiếu hoặc sai trường ({e!r}): {row}") from None
    if row.get("dataset", ds) != ds or re.sub(r"-\d+$", "", case_id) != ds:
        raise ValueError(f"{where}: case {case_id} (dataset {row.get('dataset')}) không thuộc bộ {ds}")
    return {"case_id": case_id, "service": service, "fault": fault, "repetition": rep}


def _load_answers(directory: Path) -> tuple[dict[str, list[dict]], dict[str, str]]:
    answers: dict[str, list[dict]] = {}
    hashes: dict[str, str] = {}
    for ds in DATASETS:
        f = directory / f"{ds}.jsonl"
        if not f.exists():
            continue
        raw = f.read_bytes()
        hashes[ds] = hashlib.sha256(raw).hexdigest()
        lines = raw.decode("utf-8").splitlines()
        answers[ds] = [_check_row(ds, n, json.loads(line)) for n, line in enumerate(lines, 1) if line.strip()]
    return answers, hashes


def render(answers_dir: Path, manifest: Path) -> str:
    answers, answer_hashes = _load_answers(answers_dir)
    built = build_splits(answers)
    doc = {
        "version": VERSION,
        "rcaeval": RCAEVAL_VERSION,
        "dataset_sha256": read_manifest(manifest),
        "answers_sha256": answer_hashes,
        "splits": built["splits"],
        "counts": built["counts"],
    }
    return json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--answers", type=Path, default=ROOT / "data/rcaeval/answers")
    ap.add_argument("--manifest", type=Path, default=ROOT / "data/MANIFEST")
    ap.add_argument("--out", type=Path, default=ROOT / "eval/splits/rcaeval.json")
    ap.add_argument("--force", action="store_true", help="ghi đè file split đã có dù nội dung khác")
    args = ap.parse_args(argv)
    try:
        text = render(args.answers, args.manifest)
    except (OSError, ValueError) as e:  # json.JSONDecodeError là ValueError; dòng sai đã đổi thành ValueError
        print(f"[LỖI] {e}", file=sys.stderr)
        return 1
    data = text.encode("utf-8")
    if args.out.exists() and args.out.read_bytes() != data and not args.force:
        print(f"[LỖI] {args.out} đã có và khác bản mới: file split đã commit không được đổi. "
              "Dùng --force và ghi lý do vào JOURNAL nếu thật sự cần.", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(data)
    counts = json.loads(text)["counts"]
    print(f"[OK] {args.out}: {counts} · sha256 {hashlib.sha256(data).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
