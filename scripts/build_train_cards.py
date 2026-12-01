"""Sinh thẻ sự cố tập Train cho RAG (G4-07, F9). Chạy offline trên máy có RCAEval (scripts/download_rcaeval.sh).

    python scripts/build_train_cards.py                 # → knowledge/train_incidents/cards.jsonl
    python scripts/build_train_cards.py --check         # sinh lại, so với file đã commit (exit 1 nếu khác)

Mỗi case **Train** (eval/splits/rcaeval.json, RE1-OB + RE2-SS) → 1 thẻ: dấu hiệu quan sát được ở service gốc
và các service bị kéo theo, kèm root cause + fault type (đáp án Train: được phép đưa vào RAG theo PRD §7.4).
Dấu hiệu tính bằng code từ đúng dữ liệu agent thấy (ReplayDataSource đọc đề mù, cửa sổ quanh alert_time) theo
cách chấm của BARO (median / IQR của đoạn trước alert_time), không dùng LLM, nên thẻ cùng "ngôn ngữ" với bằng
chứng lúc chẩn đoán và sinh lại được y hệt.

Luật eval: chỉ đọc case thuộc split train; script từ chối mọi case khác. Đáp án đọc qua eval/bench/splits.py.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.bench.splits import BLIND, case_dir, load_answers, load_split  # noqa: E402
from src.datasources.replay import ReplayDataSource  # noqa: E402
from src.evidence.signature import deviations, signature_sections, split_root  # noqa: E402

OUT = ROOT / "knowledge" / "train_incidents" / "cards.jsonl"
TRAIN_DATASETS = {"re1-ob": "Online Boutique", "re2-ss": "Sock Shop"}
CARD_VERSION = 1
# Độ lệch / mô tả dấu hiệu nằm ở src/evidence/signature.py: truy vấn RAG lúc chẩn đoán (G4-08) dùng chung hàm.
FAULT_LABELS = {
    "cpu": "CPU tăng cao (CPU hog / saturation)",
    "mem": "memory tăng (memory leak / OOM)",
    "disk": "disk I/O tăng (disk stress)",
    "delay": "độ trễ mạng (network delay)",
    "loss": "mất gói tin (packet loss)",
    "socket": "cạn socket / kết nối (socket exhaustion)",
}


def build_card(case_id: str, answer: dict, blind: Path = BLIND) -> dict:
    ds_name = answer["dataset"]
    if ds_name not in TRAIN_DATASETS:
        raise ValueError(f"{case_id}: bộ {ds_name} không thuộc Train")
    ds = ReplayDataSource.load(case_dir(answer, blind))
    window = ds.window()
    series = ds.metrics(window) + ds.resources(window)
    devs = deviations(series, ds.alert_time)
    root, fault = answer["service"], answer["fault"]
    root_devs, affected = split_root(devs, root)

    system = TRAIN_DATASETS[ds_name]
    fault_label = FAULT_LABELS.get(fault, fault)
    content = "\n".join(
        [
            f"# Sự cố tập Train {case_id}: {fault_label} tại {root}",
            "",
            f"Hệ thống {system} (RCAEval {ds_name.upper()}). Dấu hiệu so với nền 10 phút trước alert_time "
            "(độ lệch theo thang median / IQR như BARO).",
            "",
            *signature_sections(root_devs, affected),
            "",
            "## Kết luận",
            f"Root cause: {root}. Loại lỗi: {fault} ({fault_label}).",
        ]
    )
    return {
        "id": case_id,
        "version": CARD_VERSION,
        "dataset": ds_name,
        "system": system,
        "service": root,
        "fault": fault,
        "title": f"{case_id}: {fault} tại {root} ({system})",
        "content": content,
        "signature": {d.signal: d.z for d in root_devs},
        "affected": [{"service": d.service, "signal": d.signal, "z": d.z} for d in affected],
    }


def build_all(blind: Path = BLIND) -> list[dict]:
    train = load_split("train")
    answers = load_answers(case_ids=train)
    return [build_card(cid, answers[cid], blind) for cid in train]


def dump(cards: list[dict]) -> str:
    return "".join(json.dumps(c, ensure_ascii=False, sort_keys=True) + "\n" for c in cards)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--blind", type=Path, default=BLIND)
    parser.add_argument("--check", action="store_true", help="so với file hiện có, không ghi")
    args = parser.parse_args(argv)
    text = dump(build_all(args.blind))
    if args.check:
        same = args.out.exists() and args.out.read_text(encoding="utf-8") == text
        print("khớp" if same else f"KHÁC {args.out}: chạy lại không --check rồi commit")
        return 0 if same else 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    print(f"{text.count(chr(10))} thẻ → {args.out.relative_to(ROOT) if args.out.is_relative_to(ROOT) else args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
