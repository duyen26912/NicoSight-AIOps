-- Run as aiops_app after infra/db/bootstrap.sql. JSONB preserves the API models,
-- while keys, foreign keys and indexes enforce relationships in PostgreSQL.
CREATE TABLE incidents (
    id text PRIMARY KEY,
    data jsonb NOT NULL,
    rca jsonb,
    diagnosis_generation bigint NOT NULL DEFAULT 0,
    diagnosis_started double precision
);
CREATE INDEX incidents_status ON incidents ((data->>'status'));

CREATE TABLE alerts (
    id text PRIMARY KEY,
    incident_id text NOT NULL REFERENCES incidents(id),
    source text NOT NULL,
    dedup_key text NOT NULL,
    data jsonb NOT NULL
);
CREATE INDEX alerts_incident ON alerts(incident_id);
-- A resolved alert may fire again with the same key and a new id.
CREATE UNIQUE INDEX alerts_firing_key ON alerts(source, dedup_key)
    WHERE data->>'status' = 'firing';

CREATE TABLE proposals (
    id text PRIMARY KEY,
    incident_id text NOT NULL REFERENCES incidents(id),
    data jsonb NOT NULL
);
CREATE INDEX proposals_incident ON proposals(incident_id);

CREATE TABLE audit_log (
    id bigint PRIMARY KEY CHECK (id > 0),
    at timestamptz NOT NULL,
    actor text NOT NULL,
    action text NOT NULL,
    target text,
    outcome text NOT NULL CHECK (outcome IN ('ok', 'blocked', 'error')),
    detail jsonb NOT NULL,
    prev_hash text NOT NULL CHECK (length(prev_hash) = 64),
    hash text NOT NULL CHECK (length(hash) = 64)
);
CREATE FUNCTION reject_audit_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_log is append-only: % forbidden', TG_OP USING ERRCODE = '42501';
END;
$$;
CREATE TRIGGER audit_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION reject_audit_mutation();
ALTER TABLE audit_log ENABLE ALWAYS TRIGGER audit_append_only;
REVOKE ALL ON audit_log FROM PUBLIC, aiops_runtime;
GRANT SELECT, INSERT ON audit_log TO aiops_runtime;

-- W3: embedding dimension will be fixed by the selected embedding model.
-- The split constraint is enforced even if a future RAG writer forgets filtering.
CREATE TABLE runbooks (
    id text PRIMARY KEY, content text NOT NULL, embedding vector,
    source text NOT NULL, source_split text NOT NULL CHECK (source_split = 'runbook'),
    metadata jsonb NOT NULL DEFAULT '{}'
);
CREATE TABLE train_incidents (
    id text PRIMARY KEY, content text NOT NULL, embedding vector,
    source text NOT NULL, source_split text NOT NULL CHECK (source_split = 'train'),
    metadata jsonb NOT NULL DEFAULT '{}'
);
CREATE TABLE rejection_reasons (
    id text PRIMARY KEY, content text NOT NULL, embedding vector,
    source text NOT NULL, source_split text NOT NULL CHECK (source_split IN ('train', 'live')),
    metadata jsonb NOT NULL DEFAULT '{}'
);
