import assert from "node:assert/strict";
import test from "node:test";

import { IncidentStream } from "../lib/realtime.ts";

function harness() {
  const sockets = [];
  const timers = new Set();
  const schedule = (fn, delay) => {
    const timer = { fn, delay };
    timers.add(timer);
    return timer;
  };
  const create = (url) => {
    const socket = {
      url, closed: false,
      close() { this.closed = true; this.onclose?.({ code: 1000 }); },
      message(event) { this.onmessage?.({ data: JSON.stringify(event) }); },
    };
    sockets.push(socket);
    return socket;
  };
  const runTimer = (delay) => {
    const timer = [...timers].find((timer) => timer.delay === delay);
    assert.ok(timer, `no timer for ${delay}ms`);
    timers.delete(timer);
    timer.fn();
  };
  return {
    sockets, timers, runTimer,
    stream: new IncidentStream(() => "wss://dashboard.example/api/v1/ws", create, schedule, (timer) => timers.delete(timer)),
  };
}

test("list and detail share a socket; last unsubscribe closes and cancels timers", () => {
  const { stream, sockets, timers } = harness();
  const a = [], b = [];
  const offA = stream.subscribe((event) => a.push(event));
  const offB = stream.subscribe((event) => b.push(event));
  assert.equal(sockets.length, 1);
  assert.equal(sockets[0].url, "wss://dashboard.example/api/v1/ws");
  sockets[0].message({ type: "ready" });
  sockets[0].message({ type: "incident.created", incident_id: "inc-1" });
  assert.deepEqual(a, b);
  assert.equal(a.length, 2);
  offA();
  assert.equal(sockets[0].closed, false);
  offB();
  assert.equal(sockets[0].closed, true);
  assert.equal(timers.size, 0);
});

test("disconnect reconnects with capped backoff and ready requests fresh REST state", () => {
  const { stream, sockets, runTimer, timers } = harness();
  const events = [];
  const off = stream.subscribe((event) => events.push(event));
  for (const delay of [500, 1000, 2000, 4000, 8000, 10_000, 10_000]) {
    sockets.at(-1).onclose({ code: 1006 });
    runTimer(delay);
  }
  sockets.at(-1).message({ type: "ready" });
  assert.deepEqual(events, [{ type: "ready" }]);
  sockets.at(-1).onerror();
  assert.equal([...timers].filter((timer) => timer.delay === 500).length, 1);
  off();
  assert.equal(timers.size, 0);
});

test("silent half-open connection is closed; heartbeats reset the watchdog", () => {
  const { stream, sockets, runTimer, timers } = harness();
  const events = [];
  const off = stream.subscribe((event) => events.push(event));
  sockets[0].message({ type: "heartbeat" });
  assert.equal(events.length, 0);
  assert.equal(timers.size, 1);
  runTimer(45_000);
  assert.equal(sockets[0].closed, true);
  runTimer(500);
  assert.equal(sockets.length, 2);
  off();
});

test("malformed frames are ignored and old connections cannot update new subscribers", () => {
  const { stream, sockets, runTimer } = harness();
  const events = [];
  const off = stream.subscribe((event) => events.push(event));
  const oldMessage = sockets[0].onmessage;
  for (const data of ["broken", "null", "[]", '{"type":"other"}', '{"type":"incident.created"}']) {
    sockets[0].onmessage({ data });
  }
  assert.equal(events.length, 0);
  sockets[0].onclose({ code: 1006 });
  runTimer(500);
  oldMessage({ data: '{"type":"ready"}' });
  assert.equal(events.length, 0);
  sockets[1].message({ type: "sync.required" });
  assert.equal(events.length, 1);
  off();
});

test("native browser timer functions are invoked without a custom receiver", () => {
  const originalSchedule = globalThis.setTimeout;
  const originalCancel = globalThis.clearTimeout;
  globalThis.setTimeout = function (...args) {
    assert.ok(this == null || this === globalThis, "Window.setTimeout cannot use IncidentStream as this");
    return originalSchedule(...args);
  };
  globalThis.clearTimeout = function (...args) {
    assert.ok(this == null || this === globalThis, "Window.clearTimeout cannot use IncidentStream as this");
    return originalCancel(...args);
  };
  try {
    const stream = new IncidentStream(() => "ws://test", () => ({ close() {} }));
    const off = stream.subscribe(() => {});
    off();
  } finally {
    globalThis.setTimeout = originalSchedule;
    globalThis.clearTimeout = originalCancel;
  }
});

test("diagnosis.step reaches listeners and requires an incident id", () => {
  const { stream, sockets } = harness();
  const events = [];
  const off = stream.subscribe((event) => events.push(event));
  sockets[0].message({ type: "diagnosis.step" });
  sockets[0].message({ type: "diagnosis.step", incident_id: "inc-1", generation: 1, seq: 2, name: "ranking", status: "ok" });
  assert.equal(events.length, 1);
  assert.equal(events[0].incident_id, "inc-1");
  off();
});
