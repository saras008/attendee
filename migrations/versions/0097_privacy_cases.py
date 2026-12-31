"""Employee privacy register and preservation orders."""
from alembic import op

revision = "0097_privacy_cases"
down_revision = "0096_independent_review"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE privacy_cases (
            id uuid PRIMARY KEY, organization_id uuid NOT NULL, employee_id uuid NOT NULL,
            subject_user uuid, creator uuid NOT NULL REFERENCES users(id), reviewer uuid REFERENCES users(id),
            reference varchar(40) NOT NULL, kind varchar(16) NOT NULL, state varchar(16) NOT NULL,
            version integer NOT NULL, created_at timestamptz NOT NULL, review_at timestamptz,
            UNIQUE (organization_id, reference),
            FOREIGN KEY (organization_id, employee_id) REFERENCES employees(organization_id, id)
        )
    """)
    op.execute("CREATE INDEX ix_privacy_subject ON privacy_cases (organization_id, employee_id, kind, state)")


def downgrade():
    op.execute("DROP TABLE privacy_cases")
