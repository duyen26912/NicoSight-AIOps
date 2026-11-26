"""G4-06: kho tri thức RAG (src/services/vector_store.py, scripts/ingest_knowledge.py, migration 002).

Phần đầu không cần DB. Phần sau dùng Postgres thật (fixture persistence_db, CI đặt REQUIRE_DB_TESTS=1).
"""

from __future__ import annotations

import shutil
from types import SimpleNamespace

import psycopg
import pytest
from psycopg import errors

from scripts import ingest_knowledge as ik
from src.config import Settings
from src.services import vector_store as vs

N_RUNBOOKS = len(list(ik.RUNBOOK_DIR.glob("rb-*.md")))


# ---------------------------------------------------------------- không cần DB


def test_real_runbooks_parse_into_five_sections_each():
    chunks = ik.load_runbooks()
    assert N_RUNBOOKS >= 7
    assert len(chunks) == 5 * N_RUNBOOKS
    first = [c for c in chunks if c.metadata["runbook_id"] == "rb-02-memory-oom"]
    assert [c.id for c in first] == [f"rb-02-memory-oom#{s}" for s in ik.SECTIONS.values()]
    for c in chunks:
        assert c.source.startswith("knowledge/runbooks/rb-")
        assert c.content.startswith("# ")  # mỗi chunk đọc riêng vẫn có tiêu đề runbook
        assert c.metadata["fault_type"] and set(c.metadata["fault_type"]) <= ik.FAULT_TYPES
        assert len(c.hash) == 64


def _write_runbook(tmp_path, name="rb-99-test", frontmatter=None, sections=None):
    fm = (
        frontmatter
        if frontmatter is not None
        else (f"id: {name}\ntitle: T\nfault_type: cpu\nsignals: [latency]\nallowed_actions: [scale]\nsources: []\n")
    )
    heads = sections if sections is not None else list(ik.SECTIONS)
    body = "# Tiêu đề\n\nMở đầu.\n\n" + "".join(f"## {h}\n\nNội dung {h}.\n\n" for h in heads)
    path = tmp_path / f"{name}.md"
    path.write_text(f"---\n{fm}---\n\n{body}", encoding="utf-8")
    return path


def test_parse_runbook_rejects_bad_files(tmp_path):
    assert len(ik.parse_runbook(_write_runbook(tmp_path))) == 5
    with pytest.raises(ik.RunbookError, match="trùng tên file"):
        ik.parse_runbook(
            _write_runbook(
                tmp_path,
                name="rb-98-x",
                frontmatter=(
                    "id: rb-other\ntitle: T\nfault_type: cpu\nsignals: []\nallowed_actions: []\nsources: []\n"
                ),
            )
        )
    with pytest.raises(ik.RunbookError, match="5 mục"):
        ik.parse_runbook(_write_runbook(tmp_path, sections=list(ik.SECTIONS)[:4]))
    with pytest.raises(ik.RunbookError, match="fault_type"):
        ik.parse_runbook(
            _write_runbook(
                tmp_path,
                frontmatter=(
                    "id: rb-99-test\ntitle: T\nfault_type: gpu\nsignals: []\nallowed_actions: []\nsources: []\n"
                ),
            )
        )
    with pytest.raises(ik.RunbookError, match="allowed_actions"):
        ik.parse_runbook(
            _write_runbook(
                tmp_path,
                frontmatter=(
                    "id: rb-99-test\ntitle: T\nfault_type: cpu\nsignals: []\nallowed_actions: [delete_pod]\nsources: []\n"
                ),
            )
        )
    bare = tmp_path / "rb-97-bare.md"
    bare.write_text("# Không frontmatter\n", encoding="utf-8")
    with pytest.raises(ik.RunbookError, match="frontmatter"):
        ik.parse_runbook(bare)


def test_slugify_vietnamese():
    assert ik.slugify("Phân biệt với lỗi giống") == "phan-biet-voi-loi-giong"
    assert ik.slugify("Khi nào đưa cho người") == "khi-nao-dua-cho-nguoi"


def test_dry_run_cli():
    assert ik.main(["--dry-run"]) == 0


def test_hash_embedder_is_deterministic_and_normalized():
    a, b = vs.HashEmbedder().embed(["CPU throttling cao", "CPU throttling cao"]).vectors
    assert a == b and len(a) == vs.EMBEDDING_DIM
    assert abs(sum(v * v for v in a) - 1.0) < 1e-9


def test_settings_default_embedding_model():
    s = Settings(_env_file=None)
    assert s.model_embedding == "text-embedding-3-small"
    assert s.llm_price_embedding_per_mtok == pytest.approx(0.02)


def test_make_embedder_without_key_is_none():
    assert vs.make_embedder(Settings(_env_file=None, openai_api_key="")) is None


def test_openai_embedder_cost_and_dimension_check():
    emb = vs.OpenAIEmbedder(Settings(_env_file=None, openai_api_key="sk-test", llm_price_embedding_per_mtok=0.02))
    calls = []

    def create(model, input):
        calls.append((model, list(input)))
        data = [SimpleNamespace(index=i, embedding=[0.1] * vs.EMBEDDING_DIM) for i in range(len(input))]
        return SimpleNamespace(data=list(reversed(data)), usage=SimpleNamespace(prompt_tokens=500_000))

    emb._client = SimpleNamespace(embeddings=SimpleNamespace(create=create))
    batch = emb.embed(["a", "b"])
    assert calls == [("text-embedding-3-small", ["a", "b"])]
    assert len(batch.vectors) == 2 and batch.model == "text-embedding-3-small"
    assert batch.cost_usd == pytest.approx(0.01)

    def short(model, input):
        return SimpleNamespace(data=[SimpleNamespace(index=0, embedding=[0.1] * 3)], usage=None)

    emb._client = SimpleNamespace(embeddings=SimpleNamespace(create=short))
    with pytest.raises(ValueError, match="1536"):
        emb.embed(["a"])


def test_search_validates_sources_and_empty_query():
    store = vs.KnowledgeStore(database=None)
    assert store.search("   ").mode == "none"
    with pytest.raises(ValueError, match="không hợp lệ"):
        store.search("cpu", sources=["dev_cases"])


# ---------------------------------------------------------------- Postgres thật


@pytest.fixture
def app_conn(persistence_urls, persistence_db):
    with psycopg.connect(persistence_urls["TEST_DATABASE_URL_APP"]) as conn:
        yield conn


def _ingest(conn, chunks=None, embedder=None, **kw):
    report = ik.ingest_runbooks(conn, chunks if chunks is not None else ik.load_runbooks(), embedder, **kw)
    conn.commit()
    return report


def test_ingest_is_idempotent_and_tracks_changes(app_conn, tmp_path):
    chunks = ik.load_runbooks()
    first = _ingest(app_conn, chunks, vs.HashEmbedder())
    assert (first.written, first.embedded, first.missing_embedding) == (len(chunks), len(chunks), 0)

    again = _ingest(app_conn, chunks, vs.HashEmbedder())
    assert (again.written, again.embedded, again.unchanged, again.deleted) == (0, 0, len(chunks), 0)

    for path in ik.RUNBOOK_DIR.glob("rb-*.md"):
        shutil.copy(path, tmp_path / path.name)
    edited = tmp_path / "rb-01-cpu-saturation.md"
    edited.write_text(edited.read_text(encoding="utf-8").replace("## Cần xem\n", "## Cần xem\n\n- Dòng mới.\n"))
    (tmp_path / "rb-07-datastore.md").unlink()
    changed = _ingest(app_conn, ik.load_runbooks(tmp_path), vs.HashEmbedder())
    assert (changed.written, changed.embedded, changed.deleted) == (1, 1, 5)


def test_vector_and_keyword_search(app_conn, persistence_db):
    _ingest(app_conn, embedder=vs.HashEmbedder())
    store = vs.KnowledgeStore(persistence_db, vs.HashEmbedder())
    target = next(c for c in ik.load_runbooks() if c.id == "rb-04-packet-loss#phan-biet")
    res = store.search(target.content, k=3)
    assert res.mode == "vector" and res.embedding_model == "hash-1536"
    assert res.hits[0].id == target.id and res.hits[0].kind == "runbook"
    assert res.hits[0].metadata["runbook_id"] == "rb-04-packet-loss"

    kw = vs.KnowledgeStore(persistence_db, None).search("OOMKilled memory limit", k=5)
    assert kw.mode == "keyword" and kw.hits
    assert kw.hits[0].metadata["runbook_id"] == "rb-02-memory-oom"
    assert vs.KnowledgeStore(persistence_db, None).search("cpu", sources=["train_incident"]).hits == []


def test_embedding_failure_is_non_fatal_and_filled_later(app_conn, persistence_db):
    class Broken:
        model = "text-embedding-3-small"

        def embed(self, texts):
            raise ConnectionError("down")

    chunks = ik.load_runbooks()
    with pytest.raises(ConnectionError):
        ik.ingest_runbooks(app_conn, chunks, Broken())
    app_conn.rollback()

    report = _ingest(app_conn, chunks, Broken(), fatal_embedding=False)
    assert (report.written, report.embedded, report.embedding_error) == (len(chunks), 0, "ConnectionError")
    assert report.missing_embedding == len(chunks)
    # Chưa có vector của model → store tự chuyển sang từ khoá; truy vấn embedding lỗi cũng vậy.
    assert vs.KnowledgeStore(persistence_db, vs.HashEmbedder()).search("OOMKilled").mode == "keyword"
    assert vs.KnowledgeStore(persistence_db, Broken()).search("OOMKilled").mode == "keyword"

    filled = _ingest(app_conn, chunks, vs.HashEmbedder())
    assert (filled.written, filled.embedded, filled.missing_embedding) == (0, len(chunks), 0)


def test_embedding_column_is_fixed_to_1536(app_conn):
    with pytest.raises(errors.DataException):
        app_conn.execute(
            "INSERT INTO runbooks (id, content, source, source_split, embedding) VALUES ('x', 'c', 's', 'runbook', %s)",
            (vs.vector_literal([0.1, 0.2]),),
        )


@pytest.mark.parametrize("table", ["runbooks", "train_incidents"])
def test_runtime_reads_but_cannot_write_runbooks_or_train(persistence_db, table):
    with persistence_db.transaction() as conn:
        conn.execute(f"SELECT count(*) FROM {table}")
    for stmt in (
        f"INSERT INTO {table} (id, content, source, source_split) VALUES ('x', 'c', 's', 'runbook')",
        f"UPDATE {table} SET content = 'x'",
        f"DELETE FROM {table}",
    ):
        with pytest.raises(errors.InsufficientPrivilege), persistence_db.transaction() as conn:
            conn.execute(stmt)


def test_runtime_appends_rejection_reasons_only(persistence_db):
    with persistence_db.transaction() as conn:
        conn.execute(
            "INSERT INTO rejection_reasons (id, content, source, source_split) VALUES ('r1', 'lý do', 'inc-1', 'live')"
        )
    for stmt in ("UPDATE rejection_reasons SET content = 'x'", "DELETE FROM rejection_reasons"):
        with pytest.raises(errors.InsufficientPrivilege), persistence_db.transaction() as conn:
            conn.execute(stmt)
    hits = vs.KnowledgeStore(persistence_db, None).search("lý do", sources=["rejection"]).hits
    assert [h.id for h in hits] == ["r1"]
