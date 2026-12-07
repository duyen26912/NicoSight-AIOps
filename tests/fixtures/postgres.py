"""Real PostgreSQL fixtures; CI requires all URLs rather than silently skipping."""

import os

import psycopg
import pytest

from scripts.migrate_db import migrate
from src.services.db import Database


@pytest.fixture(scope="session")
def persistence_urls():
    urls = {
        name: os.environ.get(name, "")
        for name in ("TEST_DATABASE_URL", "TEST_DATABASE_URL_APP", "TEST_DATABASE_URL_ADMIN")
    }
    if not all(urls.values()):
        if os.environ.get("REQUIRE_DB_TESTS") == "1":
            pytest.fail("REQUIRE_DB_TESTS=1 requires runtime, app and admin TEST_DATABASE_URLs")
        pytest.skip("Set TEST_DATABASE_URL, TEST_DATABASE_URL_APP and TEST_DATABASE_URL_ADMIN")
    migrate(urls["TEST_DATABASE_URL_APP"])
    assert migrate(urls["TEST_DATABASE_URL_APP"]) == []
    return urls


@pytest.fixture
def persistence_db(persistence_urls):
    # Only this fixture's isolated test DB is reset. The production API has no
    # permission to disable the trigger or truncate audit_log.
    with psycopg.connect(persistence_urls["TEST_DATABASE_URL_APP"]) as conn:
        conn.execute("ALTER TABLE audit_log DISABLE TRIGGER audit_append_only")
        conn.execute("TRUNCATE audit_log, proposals, alerts, incidents, runbooks, train_incidents, rejection_retractions, "
                     "rejection_reasons, app_settings, postmortem_reviews, postmortems, llm_usage, change_events, "
                     "agent_steps, chat_turns, chat_sessions")
        conn.execute("ALTER TABLE audit_log ENABLE ALWAYS TRIGGER audit_append_only")
    database = Database(persistence_urls["TEST_DATABASE_URL"])
    yield database
    database.close()
