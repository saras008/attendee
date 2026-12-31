"""Dedicated placements and client review rights."""

import sqlalchemy as sa
from alembic import op

revision = "0081_driver_placements"
down_revision = "0080_driver_retention"


def upgrade():
    op.add_column(
        "client_company_users",
        sa.Column("driver_role", sa.String(16), nullable=False, server_default="viewer"),
    )
    op.add_column("report_overtime_requests", sa.Column("pic_review", sa.JSON()))
    op.execute("""CREATE TABLE driver_placements (
        id UUID PRIMARY KEY, organization_id UUID NOT NULL REFERENCES organizations(id),
        employee_id UUID NOT NULL REFERENCES employees(id),
        client_id UUID NOT NULL REFERENCES client_companies(id),
        contract_ids JSON NOT NULL, start_date DATE NOT NULL, end_date DATE,
        reserve BOOLEAN NOT NULL, terms JSON NOT NULL,
        approved_by UUID NOT NULL REFERENCES users(id), applied_at TIMESTAMPTZ,
        CONSTRAINT ex_driver_placement_no_overlap EXCLUDE USING gist
            (employee_id WITH =, daterange(start_date, end_date, '[]') WITH &&),
        CONSTRAINT ck_driver_placement_dates CHECK(end_date IS NULL OR end_date >= start_date)
    )""")
    op.create_index("ix_driver_placements_employee_id", "driver_placements", ["employee_id"])


def downgrade():
    if op.get_bind().scalar(
        sa.text("""SELECT EXISTS(SELECT FROM driver_placements)
        OR EXISTS(SELECT FROM client_company_users WHERE driver_role <> 'viewer')
        OR EXISTS(SELECT FROM report_overtime_requests WHERE pic_review IS NOT NULL)""")
    ):
        raise RuntimeError("Archive placement and review data before downgrade")
    op.drop_table("driver_placements")
    op.drop_column("report_overtime_requests", "pic_review")
    op.drop_column("client_company_users", "driver_role")
