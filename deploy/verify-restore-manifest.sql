-- Compare the results from a stable source database and its restored copy.
-- Run psql -XqAt -v ON_ERROR_STOP=1 -f verify-restore-manifest.sql on each database.
\set ON_ERROR_STOP on
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL bytea_output = 'hex';
SET LOCAL DateStyle = 'ISO, YMD';

-- Sort the row hashes so a different storage order produces the same table checksum.
-- Report each public table's name, row count and checksum without printing any row data.
SELECT format(
    'SELECT %L, count(*), encode(sha256(convert_to(coalesce(string_agg(h, '''' ORDER BY h COLLATE "C"), ''''), ''UTF8'')), ''hex'')
       FROM (SELECT encode(sha256(convert_to(to_jsonb(t)::text, ''UTF8'')), ''hex'') AS h FROM %I.%I AS t) AS rows',
    tablename, schemaname, tablename)
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY tablename COLLATE "C"
\gexec
COMMIT;
