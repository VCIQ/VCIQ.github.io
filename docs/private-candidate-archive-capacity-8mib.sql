-- Reviewed capacity-only change for the existing private archive.
-- DO NOT auto-run from CI or while rolling retention is enabled.
-- Apply separately via an authorized migration after review. No payload,
-- permission, trigger, policy, credential or other table changes.
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

LOCK TABLE vciq_private_audit.candidate_ledger_archive IN ACCESS EXCLUSIVE MODE;

DO $capacity$
DECLARE
    prior text;
BEGIN
    SELECT pg_catalog.regexp_replace(
        pg_catalog.pg_get_expr(conbin, conrelid), '[[:space:]()]', '', 'g')
    INTO prior
    FROM pg_catalog.pg_constraint
    WHERE conrelid = 'vciq_private_audit.candidate_ledger_archive'::regclass
      AND conname = 'candidate_ledger_archive_compressed_size_bytes_check'
      AND contype = 'c' AND convalidated;

    IF prior IS DISTINCT FROM 'compressed_size_bytes>=1ANDcompressed_size_bytes<=1048576'
       AND prior IS DISTINCT FROM 'compressed_size_bytes>=1ANDcompressed_size_bytes<=8388608' THEN
        RAISE EXCEPTION 'Unexpected archive capacity constraint; migration stopped';
    END IF;

    IF prior = 'compressed_size_bytes>=1ANDcompressed_size_bytes<=1048576' THEN
        ALTER TABLE vciq_private_audit.candidate_ledger_archive
            DROP CONSTRAINT candidate_ledger_archive_compressed_size_bytes_check,
            ADD CONSTRAINT candidate_ledger_archive_compressed_size_bytes_check
                CHECK (compressed_size_bytes BETWEEN 1 AND 8388608);
    END IF;
END;
$capacity$;

COMMIT;
