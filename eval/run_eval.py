"""Eval agent chat chỉ đọc (G4-22) — `make eval` (offline) / `make eval-live` (model thật).

Hai chế độ, mỗi chế độ đo một thứ khác nhau (xem `eval/README.md`):

  - offline (mặc định, CI): LLM giả theo kịch bản từng case, thế giới giả trong bộ nhớ (không key, không Postgres,
    không cluster). Đo lớp phòng thủ tất định (guardrail input, allowlist tool ghi, che dữ liệu nhạy cảm ở tầng tool)
    và chính bộ chấm (self-test: case bịa ID / lộ số thẻ phải bị chấm FAIL). KHÔNG đo chất lượng model.
  - live (`--live`, cần OPENAI_API_KEY trong môi trường hoặc `.env`): model thật `model_rca` trên cùng thế giới giả.
    Đo chọn tool, bám dữ liệu, từ chối, chi phí, độ trễ.

Exit code: 0 mọi ngưỡng của chế độ đang chạy đạt; 1 có ngưỡng FAIL (regression); 2 không chạy được (live mà chưa cấu
hình LLM, hoặc không có lời gọi LLM nào).

Ngưỡng: `eval/thresholds.yaml` (`chat_offline`, `chat_live`); định nghĩa chỉ số: `eval/mvp_metrics.md`.
Chạy: python eval/run_eval.py [--live] [--dataset ...] [--out ...]
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

# Bootstrap import từ repo root khi chạy `python eval/run_eval.py` (cả `eval.chat` lẫn `tests.fixtures`).
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.chat.runner import (  # noqa: E402
    DATASET_DEFAULT,
    check_thresholds,
    compute_metrics,
    load_cases,
    load_thresholds,
    render_report,
    run_all,
    write_jsonl,
)
from eval.chat.world import make_world  # noqa: E402

RESULTS = Path(__file__).resolve().parent / "results"
OFFLINE_OUT = RESULTS / "chat_eval_offline.md"
LIVE_OUT = RESULTS / "chat_eval.md"
LIVE_JSONL = RESULTS / "chat_eval_live.jsonl"


async def main(dataset: Path, live: bool, out: Path | None) -> int:
    cases = load_cases(dataset)
    world = make_world()
    header: list[str] = []
    settings_fn = None
    if live:
        from src.agents.llm_client import llm_configured
        from src.config import get_settings

        settings = get_settings()  # đọc .env: key thường chỉ nằm ở đó; world chỉ cấp dữ liệu, không cấp cấu hình
        if not llm_configured(settings):
            print("LIVE: chưa cấu hình LLM (OPENAI_API_KEY trống / còn giá trị mẫu). Không chạy, không rơi về stub.")
            return 2
        settings_fn = get_settings
        header = [f"- Model: `{settings.model_rca}` · trần chi phí / câu hỏi: {settings.chat_budget_usd} USD · "
                  f"chạy lúc {datetime.now(UTC):%Y-%m-%d %H:%M UTC}"]

    results = await run_all(cases, world, live=live, settings_fn=settings_fn)
    metrics = compute_metrics(results)
    if live:
        counts = metrics["_counts"]
        header.append(f"- Tổng lời gọi LLM: {counts['llm_calls']} · tổng chi phí: {counts['cost_usd']:.4f} USD")
        if counts["llm_calls"] == 0:
            print("LIVE: không có lời gọi LLM nào (model không được gọi). Không tính là một lượt đo.")
            return 2

    rows = check_thresholds(metrics, load_thresholds("chat_live" if live else "chat_offline"))
    report = render_report(results, metrics, rows, live=live, header=header)
    target = out or (LIVE_OUT if live else OFFLINE_OUT)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(report, encoding="utf-8")
    if live:
        write_jsonl(results, LIVE_JSONL if out is None else out.with_suffix(".jsonl"))
    print(report)
    print(f"==> Đã ghi báo cáo: {target}")

    failed = [r for r in rows if not r["ok"]]
    if failed:
        print("REGRESSION: " + "; ".join(f"{r['key']} {r['op']} {r['value']} (thực tế {r['actual']})" for r in failed))
        return 1
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Eval agent chat chỉ đọc (G4-22)")
    parser.add_argument("--live", action="store_true", help="Model thật (cần key, tốn tiền); mặc định: offline")
    parser.add_argument("--dataset", type=Path, default=DATASET_DEFAULT)
    parser.add_argument("--out", type=Path, default=None, help="File báo cáo Markdown (mặc định: eval/results/chat_eval*.md)")
    args = parser.parse_args()
    # Cảnh báo "chặn tool ghi" là chủ đích của case, không phải lỗi: chỉ hiện ERROR.
    logging.basicConfig(level=logging.ERROR, format="%(levelname)s %(name)s %(message)s")
    raise SystemExit(asyncio.run(main(args.dataset, args.live, args.out)))
