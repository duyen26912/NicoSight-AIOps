"""G4-02.2: tách collect.py thành hàm đọc theo nguồn KHÔNG đổi output của bản 1 lần gọi.

`tests/fixtures/collect_golden.json` sinh bằng `collect_evidence()` TRƯỚC refactor (commit c8f27d3) trên các kịch bản
dưới đây. Sổ evidence (ID, nguồn, service, câu chữ, thời điểm, ref), ghi chú, số đếm và chuỗi lời gọi DataSource
(để recording live phát lại vẫn trúng) phải giống hệt.

Sinh lại (chỉ khi CỐ Ý đổi câu chữ evidence, ghi lý do vào JOURNAL):
    python -m tests.test_agents.test_collect_refactor --write
"""

from __future__ import annotations

import json
import sys
from datetime import timedelta
from pathlib import Path

import pytest

from src.agents.collect import collect_evidence
from src.datasources.base import MetricSeries, PodStatus, Sample
from src.evidence.ledger import EvidenceLedger
from src.evidence.ranking import rank_suspects
from src.evidence.topology import build_service_graph
from src.models.incident import Alert
from tests.fixtures.fake_datasource import FAULT_AT, N_STEPS, ROOT_CAUSE, STEP, T0, FakeDataSource

GOLDEN = Path(__file__).resolve().parents[1] / "fixtures" / "collect_golden.json"


class LiveLike(FakeDataSource):
    """Thêm khả năng tuỳ chọn của live: pods, resources, edge_latency (dữ liệu xác định)."""

    def pods(self, service):
        self.calls.append(("pods", (service,)))
        if service == ROOT_CAUSE:
            return [PodStatus(service, f"{service}-abc", ready=False, restarts=2, waiting_reason="CrashLoopBackOff",
                              last_terminated_reason="OOMKilled", last_terminated_at=FAULT_AT + timedelta(minutes=1),
                              created_at=T0 - timedelta(days=1), started_at=FAULT_AT + timedelta(minutes=2))]
        return [PodStatus(service, f"{service}-xyz", ready=True, restarts=0, created_at=T0 - timedelta(days=1))]

    def resources(self, window, services=None):
        self.calls.append(("resources", (window, tuple(services or ()))))
        out = []
        for svc in services or []:
            mem, cpu, rst = [], [], []
            for i in range(N_STEPS):
                ts = T0 + STEP * i
                bad = svc == ROOT_CAUSE and ts >= FAULT_AT
                mem.append(Sample(ts, (0.95 if bad else 0.4)))
                cpu.append(Sample(ts, 0.1 + 0.01 * (i % 3)))
                rst.append(Sample(ts, 3.0 if bad else 1.0))
            out += [MetricSeries(svc, "memory_limit_ratio", mem), MetricSeries(svc, "cpu_cores", cpu),
                    MetricSeries(svc, "restarts", rst)]
        return out

    def edge_latency(self, window, services=None):
        self.calls.append(("edge_latency", (window, tuple(services or ()))))
        lat = [Sample(T0 + STEP * i, 0.4 if T0 + STEP * i >= FAULT_AT else 0.01) for i in range(N_STEPS)]
        flat = [Sample(T0 + STEP * i, 0.01) for i in range(N_STEPS)]
        return [MetricSeries("checkoutservice->paymentservice", "latency_p99_seconds", lat),
                MetricSeries("frontend->currencyservice", "latency_p99_seconds", flat)]


class BrokenLogs(FakeDataSource):
    def logs(self, service, window, limit=200):
        self.calls.append(("logs", (service, window, limit)))
        raise ConnectionError("k8s API không tới được")


ALERT = Alert(source="alertmanager", dedup_key="fp1", name="HighLatency", service="checkoutservice",
              severity="critical", summary="p99 > 1s", starts_at=FAULT_AT + timedelta(minutes=2))

SCENARIOS = {
    "fake": (FakeDataSource, []),
    "fake_alert": (FakeDataSource, [ALERT]),
    "live_like": (LiveLike, [ALERT]),
    "broken_logs": (BrokenLogs, []),
}


def run_scenario(name: str, collect=collect_evidence) -> dict:
    cls, alerts = SCENARIOS[name]
    ds = cls()
    w = ds.window()
    graph = build_service_graph(ds.topology(w))
    top5 = rank_suspects(ds, w, graph=graph, alerts=alerts)
    ds.calls.clear()  # chỉ so lời gọi của bước thu thập
    ledger = EvidenceLedger()
    report = collect(ds, w, graph, top5, alerts, ledger)
    return {
        "evidence": [e.model_dump(mode="json") for e in ledger.all()],
        "notes": report.notes,
        "counts": report.counts,
        "calls": [[c[0], [str(a) for a in c[1]]] for c in ds.calls],
    }


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_collect_evidence_output_unchanged_by_refactor(name):
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert run_scenario(name) == golden[name]


def test_golden_covers_every_source():
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    tools = {e["ref"].get("tool") for g in golden.values() for e in g["evidence"]}
    assert {"alert", "metrics.golden", "metrics.resources", "service_graph.client_latency", "k8s.pods", "k8s.logs",
            "jaeger.traces"} <= tools
    assert any(g["notes"] for g in golden.values())


if __name__ == "__main__" and "--write" in sys.argv:
    GOLDEN.write_text(json.dumps({n: run_scenario(n) for n in sorted(SCENARIOS)}, ensure_ascii=False, indent=1) + "\n",
                      encoding="utf-8", newline="\n")
    print(f"đã ghi {GOLDEN}")
