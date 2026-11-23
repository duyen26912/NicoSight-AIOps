"""Đề mù RCAEval cho agent (G3-11). Chạy sau `rcaeval-agent export` (scripts/download_rcaeval.sh gọi sẵn).

    python scripts/blind_export.py [--staging data/rcaeval/_staging] [--out data/rcaeval] [--dataset re2-ob ...]

Vào: output của `rcaeval-agent export` — `<staging>/<ds>/{manifest.json, cases/<id>/...}` (id đã ẩn danh)
và `<staging>/<ds>.answers.jsonl`.

Ra:
- `<out>/blind/<ds>/manifest.json`, `<out>/blind/<ds>/cases/<id>/task.json` + telemetry (hardlink).
  task.json giữ `alert_time` (= inject_time của case, quyết định nhóm 19/11, G3-12) và chỉ các khóa trong
  danh sách trắng `TASK_KEYS` (bỏ `inject_time`, khóa đáp án và mọi khóa lạ). Đây là thứ DUY NHẤT
  `src/datasources/replay.py` đọc.
- `<out>/answers/<ds>.jsonl`: {case_id, dataset, service, fault, repetition}, ngoài đường đọc của agent,
  chỉ eval/bench và scripts/make_splits.py đọc.

Chạy lại an toàn: dựng ở thư mục tạm rồi đổi chỗ. Exit 1 nếu `leak_problems` thấy dấu vết đáp án.
Chỉ dùng stdlib.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path

RCAEVAL_VERSION = "1.12.0"
DATASETS = ("re1-ob", "re2-ob", "re2-ss", "re2-tt", "re3-ob")
FORBIDDEN_KEYS = frozenset(
    {"inject_time", "root_cause", "root_cause_service", "fault", "fault_type", "answer", "answers"}
)
# Danh sách ứng viên chứa MỌI service / indicator của hệ (nên chứa cả đáp án một cách tự nhiên): không tính lộ.
_CANDIDATE_KEYS = ("candidate_services", "candidate_indicators")
# Danh sách TRẮNG: task.json / manifest.json của đề mù chỉ giữ các khóa này (khóa lạ ở bản RCAEval khác bị bỏ,
# kể cả khi không nằm trong FORBIDDEN_KEYS). task.json của RCAEval 1.12.0 = các khóa dưới + inject_time.
TASK_KEYS = frozenset({"case_id", "dataset", "system", "files", "candidate_services", "candidate_indicators",
                       "standard_window", "answer_format", "schema_version"})
MANIFEST_KEYS = frozenset({"dataset", "system", "schema_version"})

_spec = importlib.util.spec_from_file_location("inspect_rcaeval", Path(__file__).with_name("inspect_rcaeval.py"))
_inspect = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_inspect)
normalize_answer = _inspect.normalize_answer


def blind_task(task: dict) -> dict:
    """task.json của RCAEval → bản cho agent: inject_time đổi tên thành alert_time, chỉ giữ khóa trong TASK_KEYS."""
    if "inject_time" not in task:
        raise ValueError(f"task.json của {task.get('case_id')} thiếu inject_time")
    out = {k: v for k, v in task.items() if k in TASK_KEYS}
    out["alert_time"] = task["inject_time"]
    return out


def _dropped(doc: dict, allowed: frozenset[str]) -> set[str]:
    """Khóa bị bỏ mà không phải inject_time / khóa đáp án đã biết: báo ra để người chạy biết RCAEval đổi định dạng."""
    return set(doc) - allowed - FORBIDDEN_KEYS


def _write_json(path: Path, doc: dict) -> None:
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")


def _link(src: Path, dst: Path) -> None:
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def _load_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def export_dataset(staging_ds: Path, answers_src: Path, out_root: Path) -> int:
    """Xuất đề mù một bộ (vd. staging/re2-ob) vào out_root/blind/<ds> và out_root/answers/<ds>.jsonl. Trả số case."""
    ds = staging_ds.name
    answers = [normalize_answer(r) for r in _load_jsonl(answers_src)]
    case_dirs = sorted(p for p in (staging_ds / "cases").iterdir() if p.is_dir())
    ids = [a["case_id"] for a in answers]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        raise ValueError(f"{ds}: case_id trùng trong answers: {dup[:3]}")
    known, present = set(ids), {p.name for p in case_dirs}
    if known != present:
        raise ValueError(f"{ds}: case không có đáp án {sorted(present - known)[:3]}, "
                         f"đáp án không có case {sorted(known - present)[:3]}")

    blind_root = out_root / "blind"
    tmp = blind_root / f".tmp-{ds}"
    if tmp.exists():
        shutil.rmtree(tmp)
    (tmp / "cases").mkdir(parents=True)
    dropped: set[str] = set()
    for case in case_dirs:
        dst = tmp / "cases" / case.name
        dst.mkdir()
        for f in case.iterdir():
            if f.name == "task.json":
                task = json.loads(f.read_text(encoding="utf-8"))
                dropped |= _dropped(task, TASK_KEYS)
                _write_json(dst / "task.json", blind_task(task))
            elif f.is_file() and not f.is_symlink():
                _link(f, dst / f.name)
            else:  # thư mục con / symlink: không lặng lẽ bỏ telemetry
                shutil.rmtree(tmp)
                raise ValueError(f"{ds}/{case.name}: mục không phải file thường: {f.name}")
    manifest_src = staging_ds / "manifest.json"
    manifest = json.loads(manifest_src.read_text(encoding="utf-8")) if manifest_src.exists() else {}
    dropped |= {f"manifest.{k}" for k in _dropped(manifest, MANIFEST_KEYS)}
    manifest = {k: v for k, v in manifest.items() if k in MANIFEST_KEYS}
    manifest.update({"dataset": ds, "case_ids": [p.name for p in case_dirs], "rcaeval": RCAEVAL_VERSION})
    _write_json(tmp / "manifest.json", manifest)
    if dropped:
        print(f"[chú ý] {ds}: bỏ khóa ngoài danh sách trắng: {sorted(dropped)}", file=sys.stderr)

    problems = leak_problems(tmp, answers)
    if problems:
        shutil.rmtree(tmp)
        raise ValueError(f"{ds}: đề mù lộ đáp án: {problems[:5]}")

    final = blind_root / ds
    if final.exists():
        shutil.rmtree(final)
    tmp.replace(final)

    answers_dir = out_root / "answers"
    answers_dir.mkdir(parents=True, exist_ok=True)
    ans_tmp = answers_dir / f".{ds}.jsonl.tmp"
    ans_tmp.write_text("".join(json.dumps(a, ensure_ascii=False) + "\n" for a in answers), encoding="utf-8")
    ans_tmp.replace(answers_dir / f"{ds}.jsonl")
    return len(case_dirs)


def _keys(obj) -> set[str]:
    if isinstance(obj, dict):
        return set(obj) | {k for v in obj.values() for k in _keys(v)}
    if isinstance(obj, list):
        return {k for v in obj for k in _keys(v)}
    return set()


def leak_problems(blind_ds: Path, answers: list[dict]) -> list[str]:
    """Dấu vết đáp án trong đề mù: `<service>_<fault>` ở tên file/thư mục hay metadata, chuỗi inject_time,
    khóa đáp án. Danh sách ứng viên (candidate_*) được bỏ qua vì chứa mọi service. Rỗng = sạch."""
    needles = sorted({f"{a['service']}_{a['fault']}".lower() for a in answers if a.get("service") and a.get("fault")})
    problems: list[str] = []
    for p in sorted(blind_ds.rglob("*")):
        rel = p.relative_to(blind_ds).as_posix()
        low = rel.lower()
        for n in needles:
            if n in low:
                problems.append(f"đường dẫn {rel} chứa {n}")
        if "inject_time" in low:
            problems.append(f"đường dẫn {rel} chứa inject_time")
        if p.is_file() and p.suffix == ".json":
            doc = json.loads(p.read_text(encoding="utf-8"))
            bad_keys = _keys(doc) & FORBIDDEN_KEYS
            if bad_keys:
                problems.append(f"{rel} có khóa {sorted(bad_keys)}")
            if isinstance(doc, dict):
                doc = {k: v for k, v in doc.items() if k not in _CANDIDATE_KEYS}
            text = json.dumps(doc, ensure_ascii=False).lower()
            if "inject_time" in text:
                problems.append(f"{rel} chứa chuỗi inject_time")
            for n in needles:
                if n in text:
                    problems.append(f"{rel} chứa {n}")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--staging", type=Path, default=Path("data/rcaeval/_staging"))
    ap.add_argument("--out", type=Path, default=Path("data/rcaeval"))
    ap.add_argument("--dataset", nargs="*", default=list(DATASETS))
    args = ap.parse_args(argv)
    rc = 0
    for ds in args.dataset:
        try:
            n = export_dataset(args.staging / ds, args.staging / f"{ds}.answers.jsonl", args.out)
            print(f"[OK] {ds}: {n} case → {args.out / 'blind' / ds}")
        except (OSError, ValueError, KeyError) as e:
            print(f"[LỖI] {ds}: {e}", file=sys.stderr)
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
