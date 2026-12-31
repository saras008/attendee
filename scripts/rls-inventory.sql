-- Read only. Compare with the reviewed catalog before granting any worker membership.
SELECT c.relname AS table_name, c.relrowsecurity AS rls,
       EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid = c.oid
               AND attname = 'organization_id' AND NOT attisdropped) AS has_org,
       has_table_privilege('smart_attendance_report', c.oid, 'SELECT') AS legacy_table_select,
       coalesce((SELECT string_agg(polname, ', ' ORDER BY polname)
                 FROM pg_policy p WHERE p.polrelid = c.oid), '') AS policies
FROM pg_class c
WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p')
ORDER BY 1;
