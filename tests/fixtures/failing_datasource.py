"""FakeDataSource có thể hỏng từng phần (G5-12): Prometheus (metrics / topology) hoặc Jaeger (traces) lỗi / thiếu."""

from __future__ import annotations

import httpx

from tests.fixtures.fake_datasource import FakeDataSource


class FailingDataSource(FakeDataSource):
    """`fail_*`: raise `httpx.ConnectError` như khi dịch vụ thật không kết nối được; `empty_traces`: trả `[]`."""

    def __init__(self, *, fail_metrics=False, fail_topology=False, fail_traces=False, empty_traces=False) -> None:
        super().__init__()
        self.fail_metrics = fail_metrics
        self.fail_topology = fail_topology
        self.fail_traces = fail_traces
        self.empty_traces = empty_traces

    def metrics(self, window, services=None):
        if self.fail_metrics:
            raise httpx.ConnectError("prometheus: connection refused")
        return super().metrics(window, services)

    def topology(self, window):
        if self.fail_topology:
            raise httpx.ConnectError("prometheus: connection refused (topology)")
        return super().topology(window)

    def traces(self, service, window, limit=20):
        if self.fail_traces:
            raise httpx.ConnectError("jaeger: connection refused")
        if self.empty_traces:
            self.calls.append(("traces", (service, window, limit)))
            return []
        return super().traces(service, window, limit)
