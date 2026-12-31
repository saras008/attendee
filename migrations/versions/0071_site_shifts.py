"""Move operational references to site-owned templates in one transaction."""
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "0071_site_shifts"
down_revision = "0070_shift_review"

SCOPED = ("attendance_records", "roster_assignments", "bko_assignments",
          "patrol_route_assignments", "patrol_weekly_patterns", "patrol_weekly_pattern_revisions")


def upgrade():
    db = op.get_bind()
    sql = db.exec_driver_sql
    sql("LOCK TABLE shifts, shift_site_review, employee_daily_shifts, employee_shift_assignments, "
        "shift_rotation_assignments IN ACCESS EXCLUSIVE MODE")
    if sql("""
        SELECT 1 FROM shift_site_review r WHERE r.office_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM offices o JOIN users u ON u.id=r.actor_id AND u.is_active
            JOIN user_roles g ON g.user_id=u.id JOIN roles role ON role.id=g.role_id
            WHERE o.id=r.office_id AND o.organization_id=r.organization_id AND o.deleted_at IS NULL
            AND (role.name='super_admin' OR (role.name='hr_admin'
                 AND coalesce(g.organization_id,u.organization_id)=r.organization_id
                 AND (g.office_id IS NULL OR g.office_id=o.id)))
        ) LIMIT 1
    """).first():
        raise RuntimeError("Invalid migration reviewer or office")
    for table, end in (("employee_daily_shifts", "work_date"),
                       ("employee_shift_assignments", "effective_until"),
                       ("shift_rotation_assignments", "effective_until")):
        where = "AND x.shift_id IS NOT NULL" if table == "employee_daily_shifts" else ""
        if sql(f"""
            SELECT 1 FROM {table} x JOIN organizations org ON org.id=x.organization_id
            WHERE x.{end} >= (now() AT TIME ZONE org.timezone)::date
            {where} AND NOT EXISTS (
                SELECT 1 FROM shift_site_review r
                WHERE r.kind='{table}' AND r.record_id=x.id AND r.organization_id=x.organization_id
                AND r.office_id IS NOT NULL
            ) LIMIT 1
        """).first():
            raise RuntimeError(f"Resolve shift_site_review for {table} before activation (upgrade 0070_shift_review first)")
    for table in ("shifts", "employee_shift_assignments"):
        op.add_column(table, sa.Column("office_id", sa.UUID(), sa.ForeignKey("offices.id")))
        op.create_index(f"ix_{table}_office_id", table, ["office_id"])
    op.drop_constraint("uq_shifts_org_code", "shifts", type_="unique")
    op.create_unique_constraint("uq_shifts_office_code", "shifts", ["office_id", "code"])
    op.create_foreign_key("fk_shift_site_org", "shifts", "offices",
                          ["organization_id", "office_id"], ["organization_id", "id"])
    sql("""CREATE TEMP TABLE site_map (
        old_id uuid, site uuid, new_id uuid DEFAULT gen_random_uuid(), PRIMARY KEY(old_id,site)
    ) ON COMMIT DROP""")
    sql("""INSERT INTO site_map(old_id,site)
        SELECT record_id,office_id FROM shift_site_review WHERE kind='unused' AND office_id IS NOT NULL""")
    for table in SCOPED:
        sql(f"""INSERT INTO site_map(old_id,site)
            SELECT DISTINCT shift_id,office_id FROM {table} WHERE shift_id IS NOT NULL
            AND office_id IS NOT NULL ON CONFLICT DO NOTHING""")
    for table in ("employee_daily_shifts", "employee_shift_assignments"):
        sql(f"""INSERT INTO site_map(old_id,site)
            SELECT x.shift_id,r.office_id FROM {table} x JOIN shift_site_review r
            ON r.kind='{table}' AND r.record_id=x.id AND r.organization_id=x.organization_id
            WHERE r.office_id IS NOT NULL AND x.shift_id IS NOT NULL ON CONFLICT DO NOTHING""")
    sql("""INSERT INTO site_map(old_id,site)
        SELECT i.shift_id,r.office_id FROM shift_rotation_assignments a
        JOIN shift_rotation_items i ON i.rotation_id=a.rotation_id
        JOIN shift_site_review r ON r.kind='shift_rotation_assignments' AND r.record_id=a.id
        AND r.organization_id=a.organization_id WHERE r.office_id IS NOT NULL ON CONFLICT DO NOTHING""")

    def local_id(value, site):
        if not value:
            return value
        key = (str(value), str(site))
        if key not in mapping:
            new = uuid4()
            sql("INSERT INTO site_map VALUES ($1,$2,$3)", (value, site, new))
            mapping[key] = str(new)
        return mapping[key]

    mapping = {(str(a), str(b)): str(c) for a,b,c in sql("SELECT * FROM site_map")}
    for table, field in (("shift_schedule_weeks","draft_cells"), ("offices","scheduling_policy"),
                         ("cleaning_week_patterns","items")):
        site_col = "id" if table == "offices" else "office_id"
        for row_id, site, data in sql(f"SELECT id,{site_col},{field} FROM {table}"):
            if not data:
                continue
            if field == "draft_cells":
                for days in data.values():
                    for day, value in days.items():
                        days[day] = local_id(value, site)
            else:
                rules = data if field == "items" else data.get("staffing_targets") or []
                for rule in rules:
                    if rule.get("shift_id"):
                        rule["shift_id"] = local_id(rule["shift_id"], site)
            db.execute(sa.text(f"UPDATE {table} SET {field}=:data WHERE id=:id").bindparams(
                sa.bindparam("data", type_=sa.JSON)), {"data":data, "id":row_id})

    fields = ("organization_id,name,code,start_time,end_time,crosses_midnight,break_duration_minutes,"
              "inherit_grace,grace_period_minutes,status,created_at,updated_at")
    sql(f"""INSERT INTO shifts(id,office_id,{fields})
        SELECT m.new_id,m.site,{fields} FROM site_map m JOIN shifts s ON s.id=m.old_id""")
    # For past daily cells only, a matching duty or attendance event is site evidence.
    # Never use present-day employee membership to reconstruct a past assignment.
    sql("""
        WITH evidence AS (
            SELECT organization_id,employee_id,duty_date AS work_date,shift_id,office_id
            FROM roster_assignments WHERE shift_id IS NOT NULL
            UNION
            SELECT organization_id,employee_id,attendance_date,shift_id,office_id
            FROM attendance_records WHERE shift_id IS NOT NULL AND office_id IS NOT NULL
        ), unambiguous AS (
            SELECT organization_id,employee_id,work_date,shift_id,min(office_id::text)::uuid AS site
            FROM evidence GROUP BY organization_id,employee_id,work_date,shift_id HAVING count(*)=1
        )
        UPDATE employee_daily_shifts x SET shift_id=m.new_id
        FROM unambiguous e JOIN site_map m ON m.site=e.site AND m.old_id=e.shift_id
        JOIN organizations org ON org.id=e.organization_id
        WHERE x.organization_id=e.organization_id AND x.employee_id=e.employee_id
        AND x.work_date=e.work_date AND x.shift_id=e.shift_id
        AND x.work_date < (now() AT TIME ZONE org.timezone)::date
        AND NOT EXISTS (SELECT 1 FROM shift_site_review r WHERE r.kind='employee_daily_shifts' AND r.record_id=x.id)
    """)
    for table in SCOPED:
        sql(f"""UPDATE {table} x SET shift_id=m.new_id FROM site_map m
            WHERE x.shift_id=m.old_id AND x.office_id=m.site""")
    for table in ("employee_daily_shifts","employee_shift_assignments"):
        extra = ",office_id=m.site" if table == "employee_shift_assignments" else ""
        sql(f"""UPDATE {table} x SET shift_id=m.new_id{extra} FROM site_map m, shift_site_review r
            WHERE r.kind='{table}' AND r.record_id=x.id AND r.organization_id=x.organization_id
            AND x.shift_id=m.old_id AND r.office_id=m.site""")
    # Keep old rotations for historical assignments. One new cycle per reviewed location.
    for rotation, site in sql("""SELECT DISTINCT a.rotation_id,r.office_id FROM shift_rotation_assignments a
        JOIN shift_site_review r ON r.kind='shift_rotation_assignments' AND r.record_id=a.id
        AND r.organization_id=a.organization_id WHERE r.office_id IS NOT NULL"""):
        new = uuid4()
        sql("""INSERT INTO shift_rotations(id,organization_id,name,code,cycle_length_days,
            effective_from,effective_until,status) SELECT $1,organization_id,name,
            left(code,17)||'_'||replace($1::uuid::text,'-',''),cycle_length_days,
            effective_from,effective_until,status FROM shift_rotations WHERE id=$2""",(new,rotation))
        sql("""INSERT INTO shift_rotation_items(id,organization_id,rotation_id,position,shift_id)
            SELECT gen_random_uuid(),i.organization_id,$1,i.position,m.new_id FROM shift_rotation_items i
            JOIN site_map m ON m.old_id=i.shift_id AND m.site=$2 WHERE i.rotation_id=$3""",(new,site,rotation))
        sql("""UPDATE shift_rotation_assignments a SET rotation_id=$1 FROM shift_site_review r
            WHERE r.kind='shift_rotation_assignments' AND r.record_id=a.id AND r.office_id=$2
            AND a.rotation_id=$3""",(new,site,rotation))
    sql("""INSERT INTO audit_logs(id,organization_id,actor_id,action,resource_type,resource_id,after_data,metadata)
        SELECT gen_random_uuid(),organization_id,actor_id,'shift.migration_resolved',kind,record_id,
        json_build_object('office_id',office_id,'result','mapped'),'{}' FROM shift_site_review
        WHERE office_id IS NOT NULL""")
    # Retain the unassigned review list after activation, outside the live catalog.
    sql("DELETE FROM shift_site_review WHERE kind <> 'unused' OR office_id IS NOT NULL")
    sql("""CREATE FUNCTION lock_shift_owner() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.office_id IS NULL OR (TG_OP='UPDATE' AND NEW.office_id IS DISTINCT FROM OLD.office_id) THEN
                RAISE EXCEPTION 'Shift requires an immutable site';
            END IF;
            RETURN NEW;
        END $$""")
    sql("""CREATE TRIGGER enforce_shift_owner BEFORE INSERT OR UPDATE ON shifts
           FOR EACH ROW EXECUTE FUNCTION lock_shift_owner()""")


def downgrade():
    raise RuntimeError("Site-specific codes can overlap. Restore the verified pre-migration backup.")
