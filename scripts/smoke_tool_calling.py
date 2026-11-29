"""Smoke test tool calling của model RCA qua LLM endpoint hiện tại (G4-02.1). KHÔNG chạy trong CI.

    python scripts/smoke_tool_calling.py [--out eval/results/smoke_tool_calling.json] [--rounds 4] [--reasoning-effort none]

Không dùng dữ liệu RCAEval, không có prompt RCA: chỉ 2 tool giả (`get_weather`, `lookup_number`). Cần `OPENAI_API_KEY`
(+ `LLM_BASE_URL` nếu đi qua LiteLLM) trong `.env`; tốn vài lời gọi (< 0,01 USD với giá mặc định).

Kiểm, mỗi mục một dòng trong bảng (chạy / không, latency, token, cached token, chi phí, header chi phí):
1. `native_basic`   : tools + tool_choice auto → model có trả `tool_calls` không.
2. `parallel`       : một câu hỏi cần 3 tool → số tool call trong MỘT reply.
3. `choice_forced` / `choice_required` / `choice_none`: tôn trọng `tool_choice`.
4. `unknown_tool`   : bảo model gọi tool không khai báo → model bịa tên / endpoint báo lỗi / model từ chối.
5. `multi_round`    : hội thoại `--rounds` vòng (assistant tool_calls + tin nhắn role=tool), vòng cuối ra kết luận.
6. `json_with_tools`: `response_format=json_object` cùng lúc với tools ở vòng kết luận → content parse được JSON không.
7. `final_choice_none`: lịch sử có tool call + `tool_choice="none"` (cách vòng ép kết luận của react native).
8. `json_protocol`  : giao thức dự phòng `{"tool_calls": [...]}` trên chat JSON thường (không dùng `tools`).

Cuối cùng in ước lượng: N vòng × chi phí / vòng so với median ≤ 0,10 USD, N vòng × latency so với p90 < 180 s, và
gợi ý chốt `DIAGNOSE_TOOL_PROTOCOL` (native nếu 1, 5, 7 chạy; không thì json). Kết quả dán vào comment ticket
G4-02.1 + 1 dòng JOURNAL.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agents.llm_client import cost_from_usage, llm_configured  # noqa: E402
from src.config import get_settings  # noqa: E402

TOOLS = [
    {"type": "function", "function": {
        "name": "get_weather", "description": "Nhiệt độ hiện tại (°C) của một thành phố.",
        "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"],
                       "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "lookup_number", "description": "Tra một con số đã lưu theo tên.",
        "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"],
                       "additionalProperties": False}}},
]
FAKE = {"get_weather": lambda a: {"city": a.get("city"), "temp_c": 31 if "Hà" in str(a.get("city")) else 24},
        "lookup_number": lambda a: {"name": a.get("name"), "value": 42}}
SYSTEM = "Bạn là trợ lý kiểm thử. Dùng tool khi cần dữ liệu. Trả lời ngắn."
FINAL_JSON = 'Giờ trả lời bằng MỘT object JSON {"answer": "...", "used_tools": ["..."]}, không kèm chữ khác.'


class Probe:
    def __init__(self, settings, reasoning_effort: str | None = None):
        from openai import AsyncOpenAI

        self.s = settings
        # gpt-6-luna trên /v1/chat/completions từ chối `tools` khi reasoning_effort ≠ "none" (400, đo 27/11)
        self.reasoning_effort = reasoning_effort
        self.client = AsyncOpenAI(api_key=settings.openai_api_key, base_url=settings.llm_base_url or None,
                                  timeout=120, max_retries=0)
        self.rows: list[dict] = []

    async def call(self, check: str, messages: list[dict], **kw) -> tuple[object | None, dict]:
        t0 = time.monotonic()
        row: dict = {"check": check, "ok": False}
        if self.reasoning_effort:
            kw.setdefault("reasoning_effort", self.reasoning_effort)
        try:
            raw = await self.client.chat.completions.with_raw_response.create(model=self.s.model_rca,
                                                                               messages=messages, **kw)
            resp = raw.parse()
        except Exception as e:  # endpoint từ chối tham số = kết quả cần ghi, không phải lỗi script
            row.update(latency_s=round(time.monotonic() - t0, 2), error=f"{type(e).__name__}: {str(e)[:200]}")
            self.rows.append(row)
            return None, row
        u = resp.usage
        tin, tout = (u.prompt_tokens, u.completion_tokens) if u else (0, 0)
        details = getattr(u, "prompt_tokens_details", None) if u else None
        cached = (getattr(details, "cached_tokens", 0) or 0) if details else 0
        header = raw.headers.get("x-litellm-response-cost")
        msg = resp.choices[0].message
        row.update(latency_s=round(time.monotonic() - t0, 2), input_tokens=tin, output_tokens=tout,
                   cached_tokens=cached, cost_header=header is not None,
                   cost_usd=float(header) if header else cost_from_usage(self.s, tin, tout, cached),
                   tool_calls=[tc.function.name for tc in (msg.tool_calls or [])],
                   content=(msg.content or "")[:160])
        self.rows.append(row)
        return msg, row


def _tool_messages(msg) -> list[dict]:
    out = [{"role": "assistant", "content": msg.content, "tool_calls": [
        {"id": tc.id, "type": "function", "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
        for tc in msg.tool_calls]}]
    for tc in msg.tool_calls:
        try:
            args = json.loads(tc.function.arguments or "{}")
        except ValueError:
            args = {}
        fn = FAKE.get(tc.function.name, lambda a: {"error": "tool không tồn tại"})
        out.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(fn(args), ensure_ascii=False)})
    return out


def _is_json(text: str | None) -> bool:
    try:
        return isinstance(json.loads((text or "").strip().strip("`").removeprefix("json")), dict)
    except ValueError:
        return False


async def run(rounds: int, reasoning_effort: str | None = None) -> list[dict]:
    p = Probe(get_settings(), reasoning_effort)
    base = [{"role": "system", "content": SYSTEM}]

    msg, row = await p.call("native_basic", base + [{"role": "user", "content": "Hà Nội bây giờ bao nhiêu độ?"}],
                            tools=TOOLS, tool_choice="auto")
    row["ok"] = bool(msg and msg.tool_calls)

    q = "Cho tôi nhiệt độ Hà Nội, Đà Lạt và con số tên 'alpha' — gọi các tool cùng lúc."
    msg, row = await p.call("parallel", base + [{"role": "user", "content": q}], tools=TOOLS)
    row["ok"] = bool(msg and msg.tool_calls and len(msg.tool_calls) >= 2)

    for check, choice, want in (("choice_forced", {"type": "function", "function": {"name": "lookup_number"}},
                                 "lookup_number"), ("choice_required", "required", None), ("choice_none", "none", "")):
        msg, row = await p.call(check, base + [{"role": "user", "content": "Hà Nội bao nhiêu độ?"}], tools=TOOLS,
                                tool_choice=choice)
        names = [tc.function.name for tc in (msg.tool_calls or [])] if msg else None
        row["ok"] = msg is not None and (names == [want] if want else (not names if want == "" else bool(names)))

    msg, row = await p.call("unknown_tool", base + [{"role": "user", "content": (
        "Gọi tool `get_stock_price` cho mã VNM (tool này có thể không có trong danh sách).")}], tools=TOOLS)
    if msg is not None:
        names = [tc.function.name for tc in (msg.tool_calls or [])]
        row["behavior"] = ("bịa tên tool" if any(n not in FAKE for n in names) else
                           "gọi tool có thật" if names else "từ chối / trả lời chữ")
        row["ok"] = True  # mục này chỉ ghi hành vi; code luôn chặn tên lạ bằng allowlist

    convo = base + [{"role": "user", "content": "Lần lượt: tra nhiệt độ Hà Nội, rồi Đà Lạt, rồi con số 'alpha', "
                                                 "mỗi lượt MỘT tool. Sau đó tổng hợp."}]
    latencies, costs, ok = [], [], True
    for i in range(rounds):
        last = i == rounds - 1
        kw = {"tools": TOOLS} | ({"tool_choice": "none"} if last else {})
        msg, row = await p.call(f"multi_round_{i + 1}", convo + ([{"role": "user", "content": FINAL_JSON}] if last else []),
                                **kw)
        if msg is None:
            ok = False
            break
        latencies.append(row["latency_s"])
        costs.append(row["cost_usd"])
        if msg.tool_calls and not last:
            convo += _tool_messages(msg)
        elif last:
            row["ok"] = _is_json(msg.content)
            convo.append({"role": "assistant", "content": msg.content})
        else:
            convo.append({"role": "assistant", "content": msg.content})
            convo.append({"role": "user", "content": "Tiếp tục gọi tool còn thiếu."})
    p.rows.append({"check": "multi_round", "ok": ok and bool(latencies), "rounds": len(latencies),
                   "latency_s": round(sum(latencies), 2), "cost_usd": round(sum(costs), 6)})

    msg, row = await p.call("json_with_tools", convo + [{"role": "user", "content": FINAL_JSON}], tools=TOOLS,
                            response_format={"type": "json_object"})
    row["ok"] = bool(msg and (msg.tool_calls or _is_json(msg.content)))

    msg, row = await p.call("final_choice_none", convo + [{"role": "user", "content": FINAL_JSON}], tools=TOOLS,
                            tool_choice="none")
    row["ok"] = bool(msg and not msg.tool_calls and _is_json(msg.content))

    proto = (base[0]["content"] + ' Muốn gọi tool thì trả {"tool_calls": [{"name": "...", "args": {...}}]}; tool: '
             "get_weather(city), lookup_number(name). Kết luận thì trả {\"answer\": \"...\"}. Chỉ JSON.")
    msg, row = await p.call("json_protocol", [{"role": "system", "content": proto},
                                              {"role": "user", "content": "Hà Nội bao nhiêu độ?"}],
                            response_format={"type": "json_object"})
    try:
        row["ok"] = bool(msg and json.loads(msg.content or "{}").get("tool_calls"))
    except ValueError:
        row["ok"] = False
    return p.rows


def summarize(rows: list[dict], n_rounds: int = 6) -> dict:
    calls = [r for r in rows if "input_tokens" in r]
    per_cost = statistics.median([r["cost_usd"] for r in calls]) if calls else None
    per_lat = statistics.median([r["latency_s"] for r in calls]) if calls else None
    ok = {r["check"]: r["ok"] for r in rows}
    native = all(ok.get(k) for k in ("native_basic", "multi_round", "final_choice_none"))
    return {
        "cost_per_call_median_usd": per_cost,
        "latency_per_call_median_s": per_lat,
        "cost_header_present": any(r.get("cost_header") for r in calls),
        "prompt_cache_hit": any((r.get("cached_tokens") or 0) > 0 for r in calls),
        f"estimate_{n_rounds}_rounds_usd": None if per_cost is None else round(per_cost * n_rounds, 4),
        f"estimate_{n_rounds}_rounds_s": None if per_lat is None else round(per_lat * n_rounds, 1),
        "recommend_protocol": "native" if native else ("json" if ok.get("json_protocol") else "single"),
    }


def render(rows: list[dict], summary: dict) -> str:
    lines = ["| Kiểm | Chạy | latency (s) | in / cached / out token | chi phí (USD) | header chi phí | ghi chú |",
             "|---|---|---|---|---|---|---|"]
    for r in rows:
        tok = f"{r.get('input_tokens', '—')} / {r.get('cached_tokens', '—')} / {r.get('output_tokens', '—')}"
        note = r.get("error") or r.get("behavior") or (",".join(r.get("tool_calls") or []) or r.get("content", ""))
        lines.append(f"| {r['check']} | {'có' if r['ok'] else 'KHÔNG'} | {r.get('latency_s', '—')} | {tok} | "
                     f"{r.get('cost_usd', '—')} | {r.get('cost_header', '—')} | {str(note)[:80]} |")
    lines += ["", "```json", json.dumps(summary, ensure_ascii=False, indent=2), "```"]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # console Windows (cp1252) không in được tiếng Việt
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rounds", type=int, default=4, help="số vòng của hội thoại nhiều lượt (3–5)")
    ap.add_argument("--out", type=Path, help="ghi JSON kết quả (rows + summary)")
    ap.add_argument("--reasoning-effort", help="gửi kèm reasoning_effort mọi lời gọi (vd. none); bỏ trống = mặc định model")
    args = ap.parse_args(argv)
    if not llm_configured():
        print("Thiếu OPENAI_API_KEY (và LLM_BASE_URL nếu qua LiteLLM) trong .env", file=sys.stderr)
        return 3
    rows = asyncio.run(run(max(3, min(args.rounds, 5)), args.reasoning_effort))
    summary = summarize(rows)
    print(render(rows, summary))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({"model": get_settings().model_rca, "reasoning_effort": args.reasoning_effort,
                                        "rows": rows, "summary": summary},
                                       ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
