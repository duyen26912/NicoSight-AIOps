"""G3-09: kết nối Postgres + quyền của hai role (infra/db/bootstrap.sql).

Test tích hợp cần một Postgres đã chạy bootstrap.sql:
    TEST_DATABASE_URL      role aiops_runtime
    TEST_DATABASE_URL_APP  role aiops_app (owner schema)
Local: make db-up && make test-db. CI (ci.yml) đặt REQUIRE_DB_TESTS=1: thiếu URL thì FAIL thay vì bỏ qua.
"""

import os
import uuid

import psycopg
import pytest
from psycopg import errors, sql

from src.config import Settings
from src.services import db

RUNTIME_URL = os.environ.get("TEST_DATABASE_URL", "")
APP_URL = os.environ.get("TEST_DATABASE_URL_APP", "")


def _settings(url: str) -> Settings:
    return Settings(_env_file=None, database_url=url)


# ---------------- không cần DB ----------------


def test_database_url_default_is_empty():
    assert Settings(_env_file=None).database_url == ""


@pytest.mark.parametrize("url", ["", "sqlite:///./data/app.db"])
async def test_check_not_configured(url):
    assert await db.check(_settings(url)) == {"configured": False}


async def test_check_unreachable_reports_error_without_details():
    status = await db.check(_settings("postgresql://aiops_runtime:secret-pw@127.0.0.1:1/aiops"))
    assert status["configured"] is True and status["ok"] is False
    assert "secret-pw" not in str(status)
    assert set(status) == {"configured", "ok", "error"}


async def test_health_has_db_field(client):
    data = (await client.get("/health")).json()
    assert "configured" in data["db"]


# ---------------- tích hợp (Postgres thật) ----------------

needs_db = pytest.mark.skipif(
    not (RUNTIME_URL and APP_URL) and os.environ.get("REQUIRE_DB_TESTS") != "1",
    reason="cần TEST_DATABASE_URL + TEST_DATABASE_URL_APP (make db-up && make test-db)",
)


@pytest.fixture
def app_table():
    """Bảng tạm do aiops_app tạo (như migration), có cột vector; xoá sau test."""
    assert RUNTIME_URL and APP_URL, "REQUIRE_DB_TESTS=1 nhưng thiếu TEST_DATABASE_URL / TEST_DATABASE_URL_APP"
    name = f"g309_test_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(APP_URL, autocommit=True) as conn:
        conn.execute(sql.SQL("create table {} (id serial primary key, note text, emb vector(3))").format(sql.Identifier(name)))
    yield name
    with psycopg.connect(APP_URL, autocommit=True) as conn:
        conn.execute(sql.SQL("drop table if exists {}").format(sql.Identifier(name)))


@needs_db
async def test_check_ok_as_runtime_with_pgvector():
    status = await db.check(_settings(RUNTIME_URL))
    assert status["ok"] is True, status
    assert status["user"] == "aiops_runtime"
    assert status["server_version"].startswith("16.")
    assert status["vector"]


@needs_db
def test_roles_are_not_privileged():
    with psycopg.connect(RUNTIME_URL) as conn:
        rows = conn.execute(
            "select rolname, rolsuper, rolcreaterole, rolcreatedb, rolbypassrls from pg_roles"
            " where rolname in ('aiops_app', 'aiops_runtime') order by rolname"
        ).fetchall()
        owner = conn.execute("select pg_get_userbyid(datdba) from pg_database where datname = current_database()").fetchone()[0]
    assert rows == [("aiops_app", False, False, False, False), ("aiops_runtime", False, False, False, False)]
    assert owner == "aiops_app"


@needs_db
def test_runtime_cannot_create_tables():
    with psycopg.connect(RUNTIME_URL) as conn, pytest.raises(errors.InsufficientPrivilege):
        conn.execute("create table g309_should_fail (id int)")


@needs_db
def test_runtime_gets_dml_on_tables_created_by_app(app_table):
    t = sql.Identifier(app_table)
    with psycopg.connect(RUNTIME_URL) as conn:
        conn.execute(sql.SQL("insert into {} (note, emb) values ('a', '[1,2,3]')").format(t))
        conn.execute(sql.SQL("update {} set note = 'b'").format(t))
        dist = conn.execute(sql.SQL("select emb <-> '[1,2,4]' from {}").format(t)).fetchone()[0]
        conn.execute(sql.SQL("delete from {}").format(t))
        with pytest.raises(errors.InsufficientPrivilege):
            conn.execute(sql.SQL("drop table {}").format(t))
    assert dist == pytest.approx(1.0)


@needs_db
def test_runtime_cannot_connect_as_owner_role():
    """DATABASE_URL của backend không được là role owner (aiops_app) hay superuser."""
    with psycopg.connect(RUNTIME_URL) as conn:
        user, is_super = conn.execute("select current_user, current_setting('is_superuser')").fetchone()
    assert user == "aiops_runtime" and is_super == "off"
