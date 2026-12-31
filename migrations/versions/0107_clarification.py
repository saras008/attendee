"""Employee clarifications and references to immutable report editions."""

from alembic import op

revision = "0107_clarification"
down_revision = "0106_emergency_policy"
branch_labels = depends_on = None


def upgrade():
    op.execute("""CREATE TABLE attendance_clarifications (
        id uuid PRIMARY KEY, organization_id uuid NOT NULL REFERENCES organizations,
        employee_id uuid NOT NULL, office_id uuid NOT NULL, submitted_by uuid NOT NULL REFERENCES users,
        request_id uuid NOT NULL, assignment_id uuid, record_id uuid REFERENCES attendance_records,
        duty_date date NOT NULL, category varchar(24) NOT NULL, reason text NOT NULL, evidence text NOT NULL,
        status varchar(24) NOT NULL, deadline timestamptz NOT NULL, created_at timestamptz NOT NULL,
        edition_ids json NOT NULL, history json NOT NULL,
        FOREIGN KEY (organization_id, employee_id) REFERENCES employees(organization_id,id),
        FOREIGN KEY (organization_id, office_id) REFERENCES offices(organization_id,id),
        FOREIGN KEY (organization_id, office_id, assignment_id) REFERENCES roster_assignments(organization_id,office_id,id),
        CONSTRAINT uq_clarification_request UNIQUE (employee_id,request_id),
        CHECK (assignment_id IS NOT NULL OR record_id IS NOT NULL),
        CHECK (category IN ('absence','hours','assignment','missing_evidence','rejection')),
        CHECK (status IN ('pending','revision_requested','approved','rejected'))
    )""")
    op.create_index(
        "ix_clarification_period",
        "attendance_clarifications",
        ["organization_id", "office_id", "status", "duty_date"],
    )
    op.execute("ALTER TABLE attendance_clarifications ENABLE ROW LEVEL SECURITY")
    op.execute("""CREATE POLICY clarification_scope ON attendance_clarifications
        USING (organization_id = NULLIF(current_setting('attendance.clarification_org', true), '')::uuid)
        WITH CHECK (organization_id = NULLIF(current_setting('attendance.clarification_org', true), '')::uuid)""")


def downgrade():
    op.drop_table("attendance_clarifications")
