"""G4-14: API trang Memory (`/api/v1/knowledge/*`). Quyền + audit của thu hồi: tests/safety/test_i_memory_retract.py."""

from __future__ import annotations

import psycopg
import pytest
from httpx import ASGITransport, AsyncClient

from scripts import ingest_knowledge as ik
from src.api.deps import current_user
from src.hitl.audit import AuditLog
from src.main import app
from src.models.auth import User
from src.models.knowledge import KnowledgeSummary, RejectionPage, RunbookDetail, RunbookSummary
from src.models.proposal import Proposal
from src.services import vector_store as vs
from src.services.knowledge_catalog import KnowledgeCatalog, get_knowledge_catalog
from src.services.rejection_memory import RejectionMemory, build_record

SRE = User(username="sre1", role="sre")


@pytest.fixture
async def client():
    app.dependency_overrides[current_user] = lambda: SRE
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


async def test_reads_without_database_return_503(client):
    app.dependency_overrides[get_knowledge_catalog] = lambda: KnowledgeCatalog(None, AuditLog())
    for path in ("summary", "rejections", "runbooks", "runbooks/rb-02-memory-oom"):
        r = await client.get(f"/api/v1/knowledge/{path}")
        assert r.status_code == 503 and r.json()["error"]["code"] == "KNOWLEDGE_UNAVAILABLE", path


@pytest.mark.parametrize("query", ["status=all", "limit=0", "limit=101", "offset=-1"])
async def test_rejection_filters_are_validated(client, query):
    app.dependency_overrides[get_knowledge_catalog] = lambda: KnowledgeCatalog(None, AuditLog())
    r = await client.get(f"/api/v1/knowledge/rejections?{query}")
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_read_endpoints_with_real_store(client, persistence_db, persistence_urls):
    app.dependency_overrides[get_knowledge_catalog] = lambda: KnowledgeCatalog(persistence_db, AuditLog())
    with psycopg.connect(persistence_urls["TEST_DATABASE_URL_APP"]) as conn:
        ik.ingest_runbooks(conn, ik.load_runbooks(), vs.HashEmbedder())
        conn.commit()
    p = Proposal(id="p_api01", incident_id="inc-api", action="scale", target="frontend", replicas=3,
                 created_by="agent", requester="sre1", reject_reason="đang có đợt tải giả lập")
    RejectionMemory(persistence_db).save(build_record(p, None, rejected_by="lead1", at=p.created_at))

    s = KnowledgeSummary.model_validate((await client.get("/api/v1/knowledge/summary")).json())
    assert {x.source: x.count for x in s.sources}["rejection"] == 1 and s.rejections_active == 1

    page = RejectionPage.model_validate(
        (await client.get("/api/v1/knowledge/rejections?service=frontend&status=active&limit=10")).json())
    assert [(i.id, i.action, i.replicas, i.cited_count) for i in page.items] == [("rej-p_api01", "scale", 3, 0)]
    assert (await client.get("/api/v1/knowledge/rejections?status=retracted")).json()["total"] == 0

    books = [RunbookSummary.model_validate(b) for b in (await client.get("/api/v1/knowledge/runbooks")).json()]
    assert "rb-02-memory-oom" in {b.id for b in books}
    rb = RunbookDetail.model_validate((await client.get("/api/v1/knowledge/runbooks/rb-02-memory-oom")).json())
    assert [s.id for s in rb.sections][2] == "rb-02-memory-oom#phan-biet"
    r = await client.get("/api/v1/knowledge/runbooks/rb-99-khong-co")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
