-- Reviewed schema specification; apply through the deployment migration tool.
-- This creates a separate private archive, not a tracking_events data kind.
-- No application, browser, service_role, or public Data API access is granted.
-- The privileged migration/MCP role alone can run the initial persistence pilot.

CREATE SCHEMA IF NOT EXISTS vciq_private_audit;

CREATE TABLE vciq_private_audit.candidate_ledger_archive (
    raw_sha256 text PRIMARY KEY CHECK (raw_sha256 ~ '^[0-9a-f]{64}$'),
    compressed_sha256 text NOT NULL CHECK (compressed_sha256 ~ '^[0-9a-f]{64}$'),
    raw_size_bytes integer NOT NULL CHECK (raw_size_bytes BETWEEN 1 AND 134217728),
    compressed_size_bytes integer NOT NULL CHECK (compressed_size_bytes BETWEEN 1 AND 8388608),
    compressed_payload bytea NOT NULL,
    publication_binding jsonb NOT NULL,
    article_count integer NOT NULL CHECK (article_count >= 0),
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    CHECK (octet_length(compressed_payload) = compressed_size_bytes),
    CHECK (encode(extensions.digest(compressed_payload, 'sha256'), 'hex') = compressed_sha256),
    CHECK (jsonb_typeof(publication_binding) = 'object'),
    CHECK (publication_binding @> '{"schemaVersion":1,"state":"prepared","snapshotPath":"public/data/articles.json"}'::jsonb),
    CHECK (publication_binding ?& ARRAY[
        'schemaVersion', 'state', 'commitSha', 'treeSha', 'snapshotPath',
        'snapshotGitBlobOid', 'snapshotBytesSha256', 'inputLedgerBytesSha256',
        'rawParserCoverageComplete'
    ]),
    CHECK ((publication_binding - ARRAY[
        'schemaVersion', 'state', 'commitSha', 'treeSha', 'snapshotPath',
        'snapshotGitBlobOid', 'snapshotBytesSha256', 'inputLedgerBytesSha256',
        'rawParserCoverageComplete'
    ]) = '{}'::jsonb),
    CHECK (jsonb_typeof(publication_binding -> 'commitSha') = 'string'
        AND publication_binding ->> 'commitSha' ~ '^[0-9a-f]{40}$'),
    CHECK (jsonb_typeof(publication_binding -> 'treeSha') = 'string'
        AND publication_binding ->> 'treeSha' ~ '^[0-9a-f]{40}$'),
    CHECK (jsonb_typeof(publication_binding -> 'snapshotGitBlobOid') = 'string'
        AND publication_binding ->> 'snapshotGitBlobOid' ~ '^[0-9a-f]{40}$'),
    CHECK (jsonb_typeof(publication_binding -> 'snapshotBytesSha256') = 'string'
        AND publication_binding ->> 'snapshotBytesSha256' ~ '^[0-9a-f]{64}$'),
    CHECK (jsonb_typeof(publication_binding -> 'inputLedgerBytesSha256') = 'string'
        AND publication_binding ->> 'inputLedgerBytesSha256' ~ '^[0-9a-f]{64}$'),
    CHECK (jsonb_typeof(publication_binding -> 'rawParserCoverageComplete') = 'boolean')
);

ALTER TABLE vciq_private_audit.candidate_ledger_archive ENABLE ROW LEVEL SECURITY;
ALTER TABLE vciq_private_audit.candidate_ledger_archive FORCE ROW LEVEL SECURITY;
REVOKE ALL ON SCHEMA vciq_private_audit FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON TABLE vciq_private_audit.candidate_ledger_archive FROM PUBLIC, anon, authenticated, service_role;

CREATE FUNCTION vciq_private_audit.reject_archive_mutation()
RETURNS trigger
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
BEGIN
    RAISE EXCEPTION USING ERRCODE = '55000', MESSAGE = 'candidate ledger archive is append-only';
END;
$$;
REVOKE ALL ON FUNCTION vciq_private_audit.reject_archive_mutation()
    FROM PUBLIC, anon, authenticated, service_role;

CREATE TRIGGER candidate_ledger_no_update_delete
BEFORE UPDATE OR DELETE ON vciq_private_audit.candidate_ledger_archive
FOR EACH ROW EXECUTE FUNCTION vciq_private_audit.reject_archive_mutation();

CREATE TRIGGER candidate_ledger_no_truncate
BEFORE TRUNCATE ON vciq_private_audit.candidate_ledger_archive
FOR EACH STATEMENT EXECUTE FUNCTION vciq_private_audit.reject_archive_mutation();

COMMENT ON TABLE vciq_private_audit.candidate_ledger_archive IS
    'Private immutable prepared-ledger bytes. Persistence is not publication, deployment or independent backup verification.';
