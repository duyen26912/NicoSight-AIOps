"""Chạy chẩn đoán một lần trên cluster live, in RCAResult (MVP-03; dùng lại cho MVP-10 / MVP-13).

    # cần PROMETHEUS_URL, JAEGER_URL, KUBECONFIG_RCA_READER (xem .env.example) và OPENAI_API_KEY / LLM_BASE_URL
    python scripts/diagnose_live.py                       # cửa sổ LIVE_WINDOW_MINUTES gần nhất, LLM thật
    python scripts/diagnose_live.py --alerts              # lấy alert đang firing từ Alertmanager làm ngữ cảnh
    python scripts/diagnose_live.py --no-llm --show-prompt  # không gọi LLM: xem bằng chứng + prompt sẽ gửi
    python scripts/diagnose_live.py --out eval/results/manual/case1.json

Chỉ đọc: dùng LiveDataSource (rca-reader), không tạo proposal, không thực thi gì.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agents.diagnose import DiagnoseConfig, diagnose  # noqa: E402
from src.agents.investigator import make_llm_investigator  # noqa: E402
from src.agents.llm_client import LLMReply, llm_configured, openai_chat  # noqa: E402
from src.config import get_settings  # noqa: E402
from src.datasources.live import LiveDataSource  # noqa: E402
from src.models.incident import Alert  # noqa: E402


def firing_alerts(alertmanager_url: str) -> list[Alert]:
    r = httpx.get(alertmanager_url.rstrip("/") + "/api/v2/alerts", params={"active": "true", "silenced": "false"}, timeout=10)
    r.raise_for_status()
    out = []
    for a in r.json():
        labels = a.get("labels", {})
        if labels.get("namespace", "boutique") != "boutique" or labels.get("alertname") == "Watchdog":
            continue
        out.append(Alert(
            source="alertmanager", dedup_key=a.get("fingerprint", ""), name=labels.get("alertname", "?"),
            service=labels.get("service") or labels.get("deployment"), severity=labels.get("severity", "warning")
            if labels.get("severity") in ("critical", "error", "warning", "info") else "warning",
            summary=(a.get("annotations") or {}).get("summary", ""),
            starts_at=datetime.fromisoformat(a["startsAt"].replace("Z", "+00:00")), labels=labels,
        ))
    return out


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-llm", action="store_true", help="không gọi LLM, LLM giả trả 'chưa kết luận'")
    ap.add_argument("--show-prompt", action="store_true", help="in prompt gửi cho LLM")
    ap.add_argument("--alerts", action="store_true", help="dùng alert firing từ Alertmanager (ALERTMANAGER_URL)")
    ap.add_argument("--alertmanager-url", default="http://kps-alertmanager.monitoring.svc.cluster.local:9093")
    ap.add_argument("--incident-id", default=f"manual-{datetime.now(UTC):%Y%m%d-%H%M%S}")
    ap.add_argument("--out", type=Path, help="ghi RCAResult JSON ra file")
    args = ap.parse_args()

    prompts: list[str] = []

    async def capture(chat, messages):
        prompts.append(messages[-1]["content"])
        return await chat(messages)

    async def no_llm(messages):
        return LLMReply(content=json.dumps({"root_cause": None, "summary": "--no-llm: chưa gọi LLM"}))

    settings = get_settings()
    if not args.no_llm and not llm_configured(settings):
        print("Chưa có OPENAI_API_KEY (hoặc LLM_BASE_URL của LiteLLM). Dùng --no-llm để chỉ xem bằng chứng.", file=sys.stderr)
        return 2
    chat = no_llm if args.no_llm else openai_chat(settings)
    alerts = firing_alerts(args.alertmanager_url) if args.alerts else []
    res = await diagnose(
        LiveDataSource(settings), incident_id=args.incident_id, mode="live", alerts=alerts,
        config=DiagnoseConfig(model="no-llm" if args.no_llm else settings.model_rca),
        investigator=make_llm_investigator(lambda m: capture(chat, m)),
    )
    if args.show_prompt and prompts:
        print(prompts[0], "\n" + "=" * 80)
    body = res.model_dump(mode="json")
    text = json.dumps(body, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
    print(f"root_cause={res.root_cause} fault={res.fault_type} confidence={res.confidence} "
          f"reason={res.uncertain_reason} cost=${res.cost_usd:.4f} {res.elapsed_s:.1f}s")
    print("top5:", ", ".join(f"{s.service}({s.score:.2f})" for s in res.top5))
    print("path:", " → ".join(res.propagation_path) or "-", "| recommendation:",
          res.recommendation.model_dump() if res.recommendation else None)
    print("summary:", res.summary)
    if not args.out and not args.show_prompt:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
