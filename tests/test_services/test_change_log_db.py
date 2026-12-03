"""G5-26.1: sổ `change_events` trên Postgres thật (fixture persistence_db, CI đặt REQUIRE_DB_TESTS=1).

Ghi / đọc lại, chống trùng `dedup_key` bằng `ON CONFLICT DO NOTHING` (chỉ cần quyền INSERT), lọc theo service / thời
gian, ràng buộc CHECK. S105 (backend không sửa / xoá được) ở `tests/safety/test_t_change_log.py`.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from psycopg import errors

from src.models.changes import ChangeEvent
from src.services.change_log import PostgresChangeStore

T0 = datetime(2026, 12, 4, 10, 0, tzinfo=UTC)


def test_roundtrip_dedup_and_filter(persistence_db):
    store = PostgresChangeStore(persistence_db)
    rev = ChangeEvent(at=T0, source="k8s", service="productcatalogservice", kind="env", summary="Revision 2: env +X",
                      revision="2", dedup_key="k8s:uid:rev:2")
    first = store.add(rev)
    assert first is not None and first.id and first.created_at is not None
    assert store.add(rev) is None  # watcher khởi động lại
    store.add(ChangeEvent(at=T0 + timedelta(minutes=1), source="cicd", service="erp", kind="other", actor="ci"))
    store.add(ChangeEvent(at=T0 + timedelta(minutes=2), source="cicd", service="erp", kind="other"))  # không dedup_key
    got = store.list(T0 - timedelta(minutes=1), T0 + timedelta(hours=1))
    assert [(e.service, e.source) for e in got] == [("erp", "cicd"), ("erp", "cicd"), ("productcatalogservice", "k8s")]
    assert got[-1].summary == "Revision 2: env +X" and got[-1].revision == "2" and got[-1].at == T0
    assert [e.service for e in store.list(T0 - timedelta(minutes=1), T0 + timedelta(hours=1), ["productcatalogservice"])] \
        == ["productcatalogservice"]
    assert store.list(T0 + timedelta(hours=2), T0 + timedelta(hours=3)) == []


@pytest.mark.parametrize("column,value", [("source", "agent"), ("kind", "chaos"), ("service", " ")])
def test_check_constraints(persistence_urls, column, value):
    row = {"at": T0, "source": "k8s", "service": "a", "kind": "image", column: value}
    with psycopg.connect(persistence_urls["TEST_DATABASE_URL"]) as conn:
        with pytest.raises(errors.CheckViolation):
            conn.execute("INSERT INTO change_events (at, source, service, kind) VALUES (%s, %s, %s, %s)",
                         (row["at"], row["source"], row["service"], row["kind"]))
