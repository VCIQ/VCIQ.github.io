-- Reviewed follow-up to private-candidate-archive-schema.sql.
-- Apply once through the migration tool. This provisions authorization only:
-- it deliberately creates NOLOGIN with no password and enables no workflow.

CREATE ROLE vciq_archive_writer WITH
    NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 4 PASSWORD NULL;

ALTER ROLE vciq_archive_writer SET statement_timeout = '15s';
ALTER ROLE vciq_archive_writer SET lock_timeout = '5s';
ALTER ROLE vciq_archive_writer SET idle_in_transaction_session_timeout = '15s';
ALTER ROLE vciq_archive_writer SET search_path = pg_catalog;
ALTER ROLE vciq_archive_writer SET row_security = on;

GRANT CONNECT ON DATABASE postgres TO vciq_archive_writer;
GRANT USAGE ON SCHEMA vciq_private_audit TO vciq_archive_writer;
-- Needed for the existing compressed-payload digest CHECK constraint.
GRANT USAGE ON SCHEMA extensions TO vciq_archive_writer;
GRANT EXECUTE ON FUNCTION extensions.digest(bytea, text) TO vciq_archive_writer;
GRANT SELECT, INSERT ON TABLE vciq_private_audit.candidate_ledger_archive
    TO vciq_archive_writer;

CREATE POLICY candidate_ledger_writer_select
    ON vciq_private_audit.candidate_ledger_archive
    AS PERMISSIVE FOR SELECT TO vciq_archive_writer USING (true);
CREATE POLICY candidate_ledger_writer_insert
    ON vciq_private_audit.candidate_ledger_archive
    AS PERMISSIVE FOR INSERT TO vciq_archive_writer WITH CHECK (true);

COMMENT ON ROLE vciq_archive_writer IS
    'Dedicated private candidate archive SELECT/INSERT principal. NOLOGIN until the operator configures its protected CI credential; no publication permission.';
