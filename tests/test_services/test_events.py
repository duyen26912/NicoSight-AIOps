import asyncio

import psycopg
import pytest

from src.hitl.audit import AuditLog
from src.hitl.executor import FakeExecutor
from src.hitl.proposals import ProposalService, _IncidentServiceGateway
from src.models.incident import Alert
from src.models.proposal import ProposalCreate
from src.services import events
from src.services.db import ProposalRepository
from src.services.events import EventHub, PostgresEventBridge, publish
from src.services.incident_service import IncidentService


async def test_threadsafe_fanout_and_slow_subscriber_resync():
    hub = EventHub(queue_size=2)
    with hub.subscribe() as a, hub.subscribe() as b:
        await asyncio.to_thread(hub.publish, {"type": "incident.created", "incident_id": "inc-1"})
        assert await a.get() == await b.get()
        for _ in range(3):
            hub.publish({"type": "incident.updated"})
        await asyncio.sleep(0)
        assert await a.get() == {"type": "sync.required"}
    assert not hub._subscribers


async def test_memory_proposal_events_and_no_event_for_reads(monkeypatch):
    hub = EventHub()
    monkeypatch.setattr(events, "_hub", hub)
    incidents = IncidentService()
    with hub.subscribe() as queue:
        inc_id = incidents.ingest(Alert(source="alertmanager", dedup_key="x", name="HighLatency")).incident.id
        assert (await queue.get())["type"] == "incident.created"
        incidents.get_incident(inc_id)
        incidents.list_incidents()
        await asyncio.sleep(0)
        assert queue.empty()
        proposals = ProposalService(
            incidents=_IncidentServiceGateway(incidents), audit=AuditLog(), executor=FakeExecutor()
        )
        proposal = proposals.create(
            inc_id, ProposalCreate(action="rollout_restart", target="paymentservice"), "sre1", "sre"
        )
        event = await queue.get()
        assert event["type"] == "proposal.updated" and event["proposal_id"] == proposal.id
        assert event["incident_id"] == inc_id


async def test_postgres_notify_visible_after_commit_and_absent_after_rollback(persistence_db, persistence_urls):
    hub = EventHub()
    bridge = PostgresEventBridge(persistence_urls["TEST_DATABASE_URL"], hub)
    bridge.start()
    try:
        assert await asyncio.to_thread(bridge.ready.wait, 5)
        with hub.subscribe() as queue:
            with persistence_db.transaction():
                publish("incident.updated", "inc-commit", database=persistence_db)
                await asyncio.sleep(0.05)
                assert queue.empty()
            assert (await asyncio.wait_for(queue.get(), 3))["incident_id"] == "inc-commit"
            with pytest.raises(RuntimeError):
                with persistence_db.transaction():
                    publish("incident.updated", "inc-rollback", database=persistence_db)
                    raise RuntimeError("rollback")
            await asyncio.sleep(0.1)
            assert queue.empty()
    finally:
        await asyncio.to_thread(bridge.close)


async def test_postgres_failed_proposal_transaction_does_not_publish(persistence_db, persistence_urls, monkeypatch):
    from src.services.db import AuditRepository, IncidentRepository

    hub = EventHub()
    bridge = PostgresEventBridge(persistence_urls["TEST_DATABASE_URL"], hub)
    bridge.start()
    try:
        assert await asyncio.to_thread(bridge.ready.wait, 5)
        incidents = IncidentService(repository=IncidentRepository(persistence_db))
        inc_id = incidents.ingest(Alert(source="alertmanager", dedup_key="x", name="HighLatency")).incident.id
        audit = AuditLog(repository=AuditRepository(persistence_db))
        service = ProposalService(
            incidents=_IncidentServiceGateway(incidents),
            store=ProposalRepository(persistence_db),
            audit=audit,
            executor=FakeExecutor(),
        )

        def fail(*args, **kwargs):
            raise RuntimeError("audit failed")

        monkeypatch.setattr(audit, "append", fail)
        await asyncio.sleep(0.1)  # drain the committed incident before observing proposal writes
        with hub.subscribe() as queue:
            with pytest.raises(RuntimeError):
                service.create(inc_id, ProposalCreate(action="rollout_restart", target="paymentservice"), "sre1", "sre")
            await asyncio.sleep(0.1)
            assert queue.empty()
            assert service.store.all() == []
    finally:
        await asyncio.to_thread(bridge.close)


async def test_postgres_listener_reconnects_and_requests_resync(persistence_db, persistence_urls):
    hub = EventHub()
    bridge = PostgresEventBridge(persistence_urls["TEST_DATABASE_URL"], hub)
    bridge.start()
    try:
        assert await asyncio.to_thread(bridge.ready.wait, 5)
        with hub.subscribe() as queue:
            with psycopg.connect(persistence_urls["TEST_DATABASE_URL_ADMIN"]) as conn:
                conn.execute(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE application_name='aiops-events' AND datname=current_database()"
                )
            assert (await asyncio.wait_for(queue.get(), 5))["type"] == "sync.required"
            publish("incident.updated", "inc-after-reconnect", database=persistence_db)
            assert (await asyncio.wait_for(queue.get(), 3))["incident_id"] == "inc-after-reconnect"
    finally:
        await asyncio.to_thread(bridge.close)
