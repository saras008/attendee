"""Dated employee qualifications and job requirements, without document contents."""

from alembic import op

revision = "0101_qualifications"
down_revision = "0100_employment_exits"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE employee_qualifications (
            id uuid PRIMARY KEY, organization_id uuid NOT NULL, employee_id uuid NOT NULL,
            code varchar(60) NOT NULL, valid_from date NOT NULL, expires_on date, revoked_at timestamptz,
            FOREIGN KEY (organization_id,employee_id) REFERENCES employees(organization_id,id),
            CONSTRAINT ck_qualification_period CHECK (expires_on IS NULL OR expires_on >= valid_from),
            CONSTRAINT ck_qualification_license_source CHECK (code <> 'SIM')
        )
    """)
    op.execute(
        "CREATE INDEX ix_employee_qualifications_lookup ON employee_qualifications (organization_id,employee_id,code)"
    )
    op.execute("""
        CREATE TABLE qualification_rules (
            id uuid PRIMARY KEY, organization_id uuid NOT NULL REFERENCES organizations(id),
            service_line varchar(32) NOT NULL, office_id uuid, post_id uuid REFERENCES roster_posts(id),
            code varchar(60) NOT NULL, mandatory boolean NOT NULL, reminders json NOT NULL,
            FOREIGN KEY (organization_id,office_id) REFERENCES offices(organization_id,id),
            CONSTRAINT ck_qualification_post_site CHECK (post_id IS NULL OR office_id IS NOT NULL)
        )
    """)
    op.execute("""CREATE UNIQUE INDEX uq_qualification_scope ON qualification_rules
        (organization_id,service_line,code,office_id,post_id) NULLS NOT DISTINCT""")


def downgrade():
    op.drop_table("qualification_rules")
    op.drop_table("employee_qualifications")
