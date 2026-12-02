// Lõi stream chat (G5-18): parser SSE, reducer, streamChat (fallback 404, lỗi HTTP, đứt giữa chừng, abort).
import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api";
import type { ChatResponse, ChatStreamEvent, ChatToolCall } from "@/lib/types";

import { parseConversations, toConversation, upsertConversation } from "./chat-history";
import {
  failStream,
  initialStreamState,
  mockChatStream,
  parseSseChunk,
  reduceStream,
  stageLabel,
  stopStream,
  streamChat,
} from "./chat-stream";

const sse = (event: string, data: unknown) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;
const tool: ChatToolCall = { name: "list_incidents", args: { status: "open" }, ok: true, error: null };
const final: ChatResponse = {
  response: "Xong",
  analysis: "a",
  session_id: "s1",
  tool_calls: [tool],
  partial: false,
  cost_usd: 0.003,
};

describe("parseSseChunk", () => {
  it("parses several events in one chunk", () => {
    const text = sse("start", { session_id: "s1" }) + sse("status", { stage: "reason", iteration: 1, tools: [] });
    const { events, rest } = parseSseChunk("", text);
    expect(events.map((e) => e.event)).toEqual(["start", "status"]);
    expect(rest).toBe("");
  });

  it("keeps an event cut between two chunks until it is complete", () => {
    const text = sse("tool_call", tool);
    const cut = 20;
    const a = parseSseChunk("", text.slice(0, cut));
    expect(a.events).toEqual([]);
    const b = parseSseChunk(a.rest, text.slice(cut));
    expect(b.events).toEqual([{ event: "tool_call", data: tool }]);
  });

  it("handles a cut right in the middle of the blank-line separator", () => {
    const text = sse("start", { session_id: "s1" });
    const a = parseSseChunk("", text.slice(0, -1));
    expect(a.events).toEqual([]);
    expect(parseSseChunk(a.rest, text.slice(-1)).events).toHaveLength(1);
  });

  it("ignores ping comments, empty blocks, unknown events and broken JSON", () => {
    const text = `: ping\n\n\n\n${sse("weird", { x: 1 })}event: final\ndata: {oops\n\n${sse("start", { session_id: "s1" })}`;
    expect(parseSseChunk("", text).events).toEqual([{ event: "start", data: { session_id: "s1" } }]);
  });

  it("accepts CRLF line endings and a comment inside an event block", () => {
    const text = `: ping\r\nevent: start\r\ndata: {"session_id":"s1"}\r\n\r\n`;
    expect(parseSseChunk("", text).events).toEqual([{ event: "start", data: { session_id: "s1" } }]);
  });
});

describe("reduceStream", () => {
  const run = (events: ChatStreamEvent[]) => events.reduce(reduceStream, initialStreamState);

  it("shows tool calls as they arrive and ends with final", () => {
    const mid = run([
      { event: "start", data: { session_id: "s1" } },
      { event: "status", data: { stage: "act", iteration: 2, tools: ["list_incidents"] } },
      { event: "tool_call", data: tool },
    ]);
    expect(mid).toMatchObject({ phase: "running", sessionId: "s1", stage: "act", iteration: 2, toolCalls: [tool] });
    const end = reduceStream(mid, { event: "final", data: final });
    expect(end).toMatchObject({ phase: "done", response: final, toolCalls: [tool] });
  });

  it("keeps received tools when the stream errors, and ignores late events", () => {
    const err = run([
      { event: "tool_call", data: tool },
      { event: "error", data: { code: "LLM_FAILED", message: "x" } },
      { event: "tool_call", data: { ...tool, name: "late" } },
    ]);
    expect(err.phase).toBe("error");
    expect(err.toolCalls).toEqual([tool]);
    expect(err.error?.code).toBe("LLM_FAILED");
  });

  it("keeps received tools on connection loss or stop", () => {
    const mid = run([{ event: "tool_call", data: tool }]);
    expect(failStream(mid, { code: "NETWORK_ERROR", message: "x" })).toMatchObject({ phase: "error", toolCalls: [tool] });
    expect(stopStream(mid)).toMatchObject({ phase: "stopped", toolCalls: [tool] });
    const done = reduceStream(mid, { event: "final", data: final });
    expect(stopStream(done).phase).toBe("done");
  });

  it("keeps partial = true from final", () => {
    const end = run([{ event: "final", data: { ...final, partial: true } }]);
    expect(end.response?.partial).toBe(true);
  });
});

describe("stageLabel", () => {
  it("replaces the spinner text per stage and adds the iteration from round 2", () => {
    expect(stageLabel(initialStreamState)).toBe("Agent đang xử lý…");
    expect(stageLabel({ stage: "reason", iteration: 1, tools: [] })).toBe("Đang suy luận…");
    expect(stageLabel({ stage: "reason", iteration: 2, tools: [] })).toBe("Đang suy luận (vòng 2)…");
    expect(stageLabel({ stage: "act", iteration: 2, tools: ["fetch_logs", "get_incident"] })).toBe(
      "Đang gọi tool: fetch_logs, get_incident (vòng 2)…",
    );
  });
});

// ---------- streamChat ----------

const enc = new TextEncoder();
// Mỗi lần đọc trả một chunk; hết chunk thì đóng, hoặc báo lỗi nếu có failAfter (controller.error() bỏ chunk đang chờ).
const streamOf = (chunks: string[], failAfter?: Error) => {
  let i = 0;
  return new Response(
    new ReadableStream<Uint8Array>({
      pull(c) {
        if (i < chunks.length) c.enqueue(enc.encode(chunks[i++]));
        else if (failAfter) c.error(failAfter);
        else c.close();
      },
    }),
    { status: 200, headers: { "Content-Type": "text/event-stream" } },
  );
};

const collect = async (gen: AsyncGenerator<ChatStreamEvent>) => {
  const out: ChatStreamEvent[] = [];
  for await (const ev of gen) out.push(ev);
  return out;
};

describe("streamChat", () => {
  it("yields events across chunks, even when one is cut in the middle", async () => {
    const full = sse("start", { session_id: "s1" }) + sse("tool_call", tool) + sse("final", final);
    const res = streamOf([full.slice(0, 30), full.slice(30, 90), full.slice(90)]);
    const events = await collect(streamChat({ message: "hi" }, undefined, async () => res));
    expect(events.map((e) => e.event)).toEqual(["start", "tool_call", "final"]);
  });

  it("throws ApiError for HTTP errors before the stream opens (e.g. 429)", async () => {
    const res = new Response(JSON.stringify({ error: { code: "RATE_LIMITED", message: "slow" } }), { status: 429 });
    const err = await collect(streamChat({ message: "hi" }, undefined, async () => res)).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 429, code: "RATE_LIMITED" });
  });

  it("falls back to POST /chat when the stream endpoint is 404", async () => {
    const calls: string[] = [];
    const real = globalThis.fetch;
    globalThis.fetch = (async (url: string) => {
      calls.push(String(url));
      return new Response(JSON.stringify(final), { status: 200, headers: { "Content-Type": "application/json" } });
    }) as typeof fetch;
    try {
      const events = await collect(streamChat({ message: "hi" }, undefined, async () => new Response("", { status: 404 })));
      expect(events).toEqual([{ event: "final", data: final }]);
      expect(calls).toEqual(["/api/v1/chat"]);
    } finally {
      globalThis.fetch = real;
    }
  });

  it("emits an error event when the connection drops mid-stream", async () => {
    const res = streamOf([sse("tool_call", tool)], new TypeError("network"));
    const events = await collect(streamChat({ message: "hi" }, undefined, async () => res));
    expect(events.map((e) => e.event)).toEqual(["tool_call", "error"]);
    expect(events[1]).toMatchObject({ data: { code: "NETWORK_ERROR" } });
  });

  it("emits an error event when the stream ends without final", async () => {
    const res = streamOf([sse("start", { session_id: "s1" })]);
    const events = await collect(streamChat({ message: "hi" }, undefined, async () => res));
    expect(events.at(-1)).toMatchObject({ event: "error", data: { code: "STREAM_ENDED" } });
  });

  it("rethrows abort so the caller can switch to the stopped state", async () => {
    const res = streamOf([sse("start", { session_id: "s1" })], new DOMException("aborted", "AbortError"));
    const err = await collect(streamChat({ message: "hi" }, undefined, async () => res)).catch((e) => e);
    expect(err).toBeInstanceOf(DOMException);
    expect((err as DOMException).name).toBe("AbortError");
  });
});

describe("mockChatStream", () => {
  it("streams stages and tool calls one by one, ending with final", async () => {
    const events = await collect(mockChatStream("Tóm tắt incident", "s1", undefined, 0));
    const names = events.map((e) => e.event);
    expect(names[0]).toBe("start");
    expect(names.at(-1)).toBe("final");
    expect(names.filter((n) => n === "tool_call")).toHaveLength(2);
    expect(names.indexOf("tool_call")).toBeLessThan(names.indexOf("final"));
    const end = events.reduce(reduceStream, initialStreamState);
    expect(end.phase).toBe("done");
    expect(end.toolCalls).toHaveLength(2);
  });

  it("'/error' ends with an error event after one tool; '/429' throws before the stream", async () => {
    const events = await collect(mockChatStream("/error", "s1", undefined, 0));
    expect(events.map((e) => e.event).slice(-2)).toEqual(["tool_call", "error"]);
    const err = await collect(mockChatStream("/429", "s1", undefined, 0)).catch((e) => e);
    expect(err).toMatchObject({ status: 429, code: "RATE_LIMITED" });
  });

  it("stops with AbortError when aborted while waiting", async () => {
    const ctrl = new AbortController();
    const gen = mockChatStream("hi", "s1", ctrl.signal, 50);
    await gen.next(); // start
    const next = gen.next();
    ctrl.abort();
    await expect(next).rejects.toMatchObject({ name: "AbortError" });
  });
});

describe("history keeps finished, stopped and failed messages", () => {
  it("round-trips a stopped message and an error message with the tools received so far", () => {
    const at = "2026-12-02T09:00:00.000Z";
    const conv = toConversation("s1", [
      { role: "user", text: "hỏi", at },
      { role: "agent", text: "Đã dừng: agent chưa trả lời xong.", at, toolCalls: [tool] },
      { role: "error", text: "Agent gặp lỗi (LLM_FAILED): x", at, toolCalls: [tool] },
    ]);
    const back = parseConversations(JSON.stringify(upsertConversation([], conv)));
    expect(back[0].messages.map((m) => m.toolCalls?.length ?? 0)).toEqual([0, 1, 1]);
  });
});
