"""G5-12: pipeline chẩn đoán đầu-cuối khi phụ thuộc lỗi — `diagnose()` + graph THẬT, chỉ LLM / datasource là giả.

Bất biến: dù LLM timeout / 5xx / chậm / sai định dạng, Prometheus hoặc Jaeger lỗi, thiếu trace — incident luôn rời
`diagnosing`, có `rca`, kết quả và lý do xác định, và WebSocket nhận đủ sự kiện.
"""

from __future__ import annotations

import pytest

from src.config import get_settings
from src.services import events
from tests.fixtures import fake_llm
from tests.fixtures.failing_datasource import FailingDataSource
from tests.fixtures.pipeline_env import Env


@pytest.fixture(autouse=True)
def no_recordings(monkeypatch):
    """Không ghi recording ra đĩa máy dev."""
    monkeypatch.setattr(get_settings(), "recordings_dir", "")


@pytest.fixture
def published(monkeypatch):
    """Bắt mọi `events.publish` (cài trước `ingest`)."""
    seen: list[tuple[str, str | None]] = []

    def spy(kind, incident_id=None, *, proposal_id=None, database=None):
        seen.append((kind, incident_id))

    monkeypatch.setattr(events, "publish", spy)
    return seen


def check_settled(inc, *, uncertain: bool = True):
    assert inc.status != "diagnosing" and inc.rca is not None
    if uncertain:
        assert inc.status == "uncertain"
        assert inc.timeline[-1].message.startswith("Giao SRE")


# ---------------- LLM ----------------
def test_llm_timeout_error_ends_uncertain_timeout():
    inc = Env(fake_llm.raising(TimeoutError()), FailingDataSource()).run()[1]
    check_settled(inc)
    assert inc.rca.uncertain_reason == "timeout"


def test_llm_5xx_ends_uncertain_error():
    inc = Env(fake_llm.raising(RuntimeError("503 Service Unavailable")), FailingDataSource()).run()[1]
    check_settled(inc)
    assert inc.rca.uncertain_reason == "error"


def test_llm_slow_hits_timeout():
    inc = Env(fake_llm.sleeping(2), FailingDataSource(), timeout_s=0.5).run()[1]
    check_settled(inc)
    assert inc.rca.uncertain_reason == "timeout"


def test_llm_malformed_output_ends_uncertain_error():
    inc = Env(fake_llm.malformed(), FailingDataSource()).run()[1]
    check_settled(inc)
    assert inc.rca.uncertain_reason == "error"


# ---------------- Prometheus ----------------
def test_prometheus_down_ends_uncertain_without_llm_call():
    env = Env(fake_llm.concluding(("metrics", "logs", "traces")), FailingDataSource(fail_metrics=True))
    inc = env.run()[1]
    check_settled(inc)
    assert inc.rca.uncertain_reason == "error" and "Không đọc được dữ liệu" in inc.rca.summary
    assert env.chat.calls == 0


def test_topology_down_ends_uncertain_without_llm_call():
    env = Env(fake_llm.concluding(("metrics", "logs", "traces")), FailingDataSource(fail_topology=True))
    inc = env.run()[1]
    check_settled(inc)
    assert inc.rca.uncertain_reason == "error" and "Không đọc được dữ liệu" in inc.rca.summary
    assert env.chat.calls == 0


# ---------------- Jaeger / thiếu trace ----------------
def test_jaeger_down_single_source_ends_uncertain():
    inc = Env(fake_llm.concluding(("metrics",)), FailingDataSource(fail_traces=True)).run()[1]
    check_settled(inc)
    assert inc.rca.uncertain_reason == "insufficient_sources"


def test_jaeger_down_two_sources_degrades_to_proposal():
    """Ca (b) của D3: đủ 2 nguồn (metrics + logs) thì kết luận mức `medium`, chờ duyệt — xuống cấp có kiểm soát."""
    inc = Env(fake_llm.concluding(("metrics", "logs")), FailingDataSource(fail_traces=True)).run()[1]
    check_settled(inc, uncertain=False)
    assert inc.status == "awaiting_approval"
    assert inc.rca.confidence == "medium" and inc.rca.top5
    assert all(e.source != "traces" for e in inc.rca.evidence)


def test_missing_traces_single_source_ends_uncertain():
    inc = Env(fake_llm.concluding(("metrics",)), FailingDataSource(empty_traces=True)).run()[1]
    check_settled(inc)
    assert inc.rca.uncertain_reason == "insufficient_sources"


# ---------------- sự kiện ----------------
def test_failure_publishes_three_updates(published):
    inc_id, inc = Env(fake_llm.raising(RuntimeError("503")), FailingDataSource()).run()
    check_settled(inc)
    mine = [k for k, i in published if i == inc_id]
    assert mine == ["incident.created", "incident.updated", "incident.updated", "incident.updated"]
