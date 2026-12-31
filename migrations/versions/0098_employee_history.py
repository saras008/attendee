"""Track employment history independently from login and employee identity."""

from alembic import op

revision = "0098_employee_history"
down_revision = "0097_privacy_cases"
branch_labels = depends_on = None

ORIGINAL = "'active','onboarding','on_leave','terminated'"
EXTENDED = ORIGINAL + ",'draft','suspended','exiting','archived'"


def statuses(values):
    op.drop_constraint("ck_employees_employment_status", "employees", type_="check")
    op.create_check_constraint(
        "ck_employees_employment_status", "employees", f"employment_status IN ({values})"
    )


def upgrade():
    statuses(EXTENDED)
    op.create_check_constraint(
        "ck_employee_restricted",
        "employees",
        "employment_status NOT IN ('draft','suspended','archived') OR status='inactive'",
    )
    op.execute("""
        CREATE TABLE employment_history (
            id bigserial PRIMARY KEY, organization_id uuid NOT NULL, employee_id uuid NOT NULL,
            period integer NOT NULL, employment_status varchar(30) NOT NULL, hire_date date,
            effective_at timestamptz NOT NULL, source varchar(12) NOT NULL,
            FOREIGN KEY (organization_id,employee_id) REFERENCES employees(organization_id,id)
        )
    """)
    op.execute(
        "CREATE INDEX ix_history_employee ON employment_history (organization_id, employee_id, id)"
    )
    op.execute("""
        INSERT INTO employment_history
            (organization_id,employee_id,period,employment_status,hire_date,effective_at,source)
        SELECT organization_id,id,1,employment_status,hire_date,statement_timestamp(),'baseline' FROM employees
    """)


def downgrade():
    # Validate old status compatibility before removing any history.
    statuses(ORIGINAL)
    op.drop_constraint("ck_employee_restricted", "employees", type_="check")
    op.drop_table("employment_history")
