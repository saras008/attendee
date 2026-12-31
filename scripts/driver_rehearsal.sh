# Sourced only by driver_release_local.sh in a fresh disposable container.
set -euo pipefail
: "${pg:?Missing disposable database container}"
sql() {
  local database=$1
  shift
  docker exec -i "$pg" psql -XqAt -v ON_ERROR_STOP=1 -U postgres -d "$database" "$@"
}
sql rehearsal <<'SQL'
BEGIN;
CREATE TEMP TABLE sample AS
SELECT gen_random_uuid() employee, gen_random_uuid() post, gen_random_uuid() assignment,
       gen_random_uuid() attendance, n, line
FROM unnest(ARRAY['security','cleaning','manpower','manpower']) WITH ORDINALITY AS s(line,n);
INSERT INTO organizations(id,name,code) VALUES (gen_random_uuid(),'Stage eight','LOCAL8'),(gen_random_uuid(),'Control','CONTROL8');
SELECT id AS org FROM organizations WHERE code='LOCAL8' \gset
INSERT INTO offices(id,organization_id,name,code,latitude,longitude)
VALUES (gen_random_uuid(),:'org','Pool','POOL',-6.2,106.8) RETURNING id AS site \gset
INSERT INTO users(id,organization_id,full_name,email,password_hash)
VALUES (gen_random_uuid(),:'org','Synthetic HR','hr8@example.invalid','disabled');
INSERT INTO employees(id,organization_id,full_name,employee_number,service_line)
SELECT employee,:'org','Synthetic '||n,'TEST-'||n,line FROM sample;
INSERT INTO roster_posts(id,organization_id,office_id,name,code,service_line)
SELECT post,:'org',:'site','Post '||n,'P'||n,line FROM sample WHERE n<=3;
INSERT INTO roster_assignments(id,organization_id,office_id,post_id,employee_id,duty_date,planned_start,planned_end,status,service_line)
SELECT assignment,:'org',:'site',post,employee,'2025-01-02','2025-01-02 01:00+00','2025-01-02 10:00+00','completed',line
FROM sample WHERE n<=3;
INSERT INTO attendance_records(id,organization_id,employee_id,office_id,attendance_type,occurred_at,
    attendance_date,actual_check_in,actual_check_out,attendance_status,idempotency_key,roster_assignment_id,
    actual_work_minutes,late_minutes,overtime_minutes)
SELECT attendance,:'org',employee,:'site','check_in','2025-01-02 01:00+00','2025-01-02','2025-01-02 01:00+00',
    '2025-01-02 10:00+00','present','local8-'||n,CASE WHEN n<=3 THEN assignment END,480+n,n,2*n FROM sample;
UPDATE roster_assignments r SET attendance_record_id=s.attendance FROM sample s WHERE r.id=s.assignment;
COMMIT;
SQL

# Compare totals by tenant, office, date and evidenced service, including unknowns.
summary() {
  local line='r.service_line'
  if [[ "$2" = migrated ]]; then line='a.service_line_at_entry'; fi
  sql "$1" <<SQL
SELECT a.organization_id,a.office_id,a.attendance_date,coalesce($line,'unknown'),count(*),
       sum(a.actual_work_minutes),sum(a.late_minutes),sum(a.overtime_minutes),
       array_agg(a.id ORDER BY a.id)
FROM attendance_records a LEFT JOIN roster_assignments r ON a.roster_assignment_id=r.id
GROUP BY 1,2,3,4 ORDER BY 1,2,3,4;
SQL
}
backup() {
  docker exec "$pg" pg_dump -U postgres -Fc -f "/tmp/$1.dump" rehearsal
}
restore() {
  docker exec "$pg" createdb -U postgres "$1"
  docker exec "$pg" pg_restore --exit-on-error -U postgres -d "$1" "/tmp/$1.dump"
}
verify_summary() {
  local actual
  actual=$(summary "$1" "$2")
  if [[ "$baseline" != "$actual" ]]; then echo "Historical totals differ in $1" >&2; exit 1; fi
}
baseline=$(summary rehearsal legacy)
[[ $(echo "$baseline" | wc -l) -eq 4 ]]
backup before_driver
.venv/bin/alembic upgrade head
verify_summary rehearsal migrated
[[ $(sql rehearsal <<<"SELECT count(*) FROM organizations WHERE driver_enabled") = 0 ]]
echo "Historical totals match. Activation off."
org_id=$(sql rehearsal <<<"SELECT id FROM organizations WHERE code='LOCAL8'")
review=$(sql rehearsal -v organization_id="$org_id" < scripts/driver_hr_review.sql)
[[ "$review" == *"|Tanpa roster" && "$review" != *$'\n'* ]]
echo "One unverified record for HR. No inferred service."
restore before_driver
verify_summary before_driver legacy
[[ $(sql before_driver <<<"SELECT version_num FROM alembic_version") = 0071_site_shifts ]]
echo "Pre-activation restore verified."
sql rehearsal <<'SQL'
UPDATE organizations SET driver_enabled=true WHERE code='LOCAL8';
INSERT INTO driver_transfers(employee_id,organization_id,effective_date,requested_by)
SELECT e.id,e.organization_id,'2025-01-03',u.id FROM employees e JOIN users u USING(organization_id)
WHERE e.employee_number='TEST-3' AND u.email='hr8@example.invalid';
SQL
# Run one real scheduler iteration against synthetic data and verify its heartbeat.
.venv/bin/python - <<'PYTHON'
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from app.jobs import driver_transfers as worker


async def once():
    with TemporaryDirectory() as tmp:
        worker.HEARTBEAT = Path(tmp) / "heartbeat"
        task = asyncio.create_task(worker.serve())
        try:
            async with asyncio.timeout(45):
                while not worker.HEARTBEAT.exists():
                    await asyncio.sleep(0.1)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


asyncio.run(once())
PYTHON
.venv/bin/python -m app.driver.transfers
backup after_driver
restore after_driver
for db in rehearsal after_driver; do
  verify_summary "$db" migrated
  [[ $(sql "$db" <<<"SELECT count(*) FROM employees e JOIN driver_transfers t ON e.id=t.employee_id WHERE e.service_line='driver' AND t.applied_at IS NOT NULL") = 1 ]]
  [[ $(sql "$db" <<<"SELECT count(*) FROM organizations WHERE driver_enabled") = 1 ]]
  [[ $(sql "$db" <<<"SELECT count(*) FROM audit_logs WHERE action='driver.transfer_applied'") = 1 ]]
  [[ $(sql "$db" <<<"SELECT count(*) FROM attendance_records WHERE service_line_at_entry IS NULL") = 1 ]]
done
echo "Transfer, historical totals and post-activation restore verified."
