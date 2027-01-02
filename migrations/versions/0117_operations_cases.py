"""Open one auditable follow-up per published site, service, duty day and shift."""

from alembic import op

revision = "0117_operations_cases"
down_revision = "0116_overtime_snapshot"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE operations_case_policies (
            office_id uuid PRIMARY KEY,
            organization_id uuid NOT NULL,
            settings jsonb NOT NULL,
            revision int NOT NULL,
            FOREIGN KEY (organization_id,office_id) REFERENCES offices(organization_id,id)
        )
    """)
    op.execute("""
        CREATE TABLE operations_cases (
            id uuid PRIMARY KEY,
            organization_id uuid NOT NULL,
            office_id uuid NOT NULL,
            service_line varchar(20) NOT NULL,
            duty_date date NOT NULL,
            shift_key varchar(64) NOT NULL,
            shortage int NOT NULL CHECK (shortage > 0),
            priority varchar(16) NOT NULL,
            status varchar(16) NOT NULL CHECK (status IN ('new','accepted','working','verification','closed')),
            owner_id uuid REFERENCES users(id),
            opened_at timestamptz NOT NULL,
            responded_at timestamptz,
            closed_at timestamptz,
            due_at timestamptz,
            level int NOT NULL CHECK (level BETWEEN 0 AND 3),
            revision int NOT NULL,
            history jsonb NOT NULL,
            policy jsonb NOT NULL DEFAULT '{}'::jsonb,
            FOREIGN KEY (organization_id,office_id) REFERENCES offices(organization_id,id),
            CONSTRAINT uq_operations_case UNIQUE(office_id,service_line,duty_date,shift_key)
        )
    """)
    op.execute(
        "CREATE INDEX ix_operations_due ON operations_cases(due_at) WHERE due_at IS NOT NULL"
    )
    op.execute(
        "CREATE INDEX ix_operations_scope ON operations_cases(organization_id,office_id,status)"
    )
    op.execute("""
        INSERT INTO operations_cases (
          id, organization_id, office_id, service_line, duty_date, shift_key, shortage,
          priority, status, opened_at, due_at, level, revision, history
        )
        SELECT gen_random_uuid(), w.organization_id, w.office_id, s->>'service_line',
               (s->>'date')::date, s->>'shift_id', SUM((s->>'shortage')::int),
               'high', 'new', MIN(COALESCE(r.decided_at,r.created_at)),
               MIN(COALESCE(r.decided_at,r.created_at)) + interval '15 minutes', 0, 1,
               jsonb_build_array(jsonb_build_object('action','import','at',now()))
        FROM shift_exception_requests r JOIN shift_schedule_weeks w ON w.id=r.week_id
        CROSS JOIN LATERAL jsonb_array_elements(r.shortages) s
        WHERE r.status='approved' AND r.follow_up_closed_at IS NULL AND (s->>'shortage')::int > 0
        GROUP BY w.organization_id,w.office_id,s->>'service_line',(s->>'date')::date,s->>'shift_id'
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM operations_cases) OR EXISTS (SELECT FROM operations_case_policies)
          THEN RAISE EXCEPTION 'Preserve operational history before downgrade'; END IF;
        END $$
    """)
    op.drop_table("operations_cases")
    op.drop_table("operations_case_policies")
