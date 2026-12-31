"""Time-limited, independently approved extensions to attendance windows."""

from alembic import op

revision = "0106_emergency_policy"
down_revision = "0105_support"
branch_labels = depends_on = None


def upgrade():
    op.execute("""CREATE TABLE attendance_emergency_policies (
        id uuid PRIMARY KEY, organization_id uuid NOT NULL REFERENCES organizations,
        office_id uuid NOT NULL, starts_at timestamptz NOT NULL, ends_at timestamptz NOT NULL,
        extra_minutes integer NOT NULL CHECK(extra_minutes BETWEEN 1 AND 120),
        reason text NOT NULL, evidence text NOT NULL, submitted_by uuid NOT NULL REFERENCES users,
        submitted_at timestamptz NOT NULL, decided_by uuid REFERENCES users, decided_at timestamptz,
        status varchar(12) NOT NULL CHECK(status IN ('pending','approved','rejected')),
        FOREIGN KEY(organization_id,office_id) REFERENCES offices(organization_id,id),
        CHECK(ends_at > starts_at AND ends_at <= starts_at + interval '24 hours'),
        CHECK((status='pending' AND decided_by IS NULL AND decided_at IS NULL) OR
              (status<>'pending' AND decided_by IS NOT NULL AND decided_at IS NOT NULL AND decided_by<>submitted_by)),
        CONSTRAINT ex_emergency_policy_overlap EXCLUDE USING gist
            (office_id WITH =, tstzrange(starts_at,ends_at,'[)') WITH &&) WHERE (status='approved'))""")
    op.create_index(
        "ix_emergency_policy_site",
        "attendance_emergency_policies",
        ["organization_id", "office_id", "ends_at"],
    )


def downgrade():
    op.drop_table("attendance_emergency_policies")
