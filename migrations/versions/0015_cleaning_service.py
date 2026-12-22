"""add cleaning service operations on shared workforce and site records

Revision ID: 0015_cleaning_service
Revises: 0014_client_companies
Create Date: 2026-12-01
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0015_cleaning_service"
down_revision = "0014_client_companies"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_roster_assignments_org_office_id",
        "roster_assignments",
        ["organization_id", "office_id", "id"],
    )

    op.create_table(
        "cleaning_areas",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("office_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("floor_label", sa.String(length=80), nullable=True),
        sa.Column("instruction", sa.Text(), nullable=True),
        sa.Column("checklist_items", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_cleaning_areas_organization_id_organizations",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "office_id"],
            ["offices.organization_id", "offices.id"],
            name="fk_cleaning_areas_office",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="fk_cleaning_areas_created_by_users",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_cleaning_areas"),
        sa.UniqueConstraint(
            "organization_id", "office_id", "id",
            name="uq_cleaning_areas_org_office_id",
        ),
        sa.UniqueConstraint(
            "organization_id", "office_id", "code",
            name="uq_cleaning_areas_office_code",
        ),
        sa.CheckConstraint("status IN ('active','inactive')", name="ck_cleaning_areas_status"),
    )
    op.create_index(
        "ix_cleaning_areas_organization_id", "cleaning_areas", ["organization_id"]
    )
    op.create_index("ix_cleaning_areas_office_id", "cleaning_areas", ["office_id"])

    op.create_table(
        "cleaning_area_assignments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("office_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cleaning_area_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("roster_assignment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("planned_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("planned_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sequence", sa.Integer(), server_default="0", nullable=False),
        sa.Column("supervisor_employee_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("instruction_override", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_cleaning_area_assignments_organization_id_organizations",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "office_id", "cleaning_area_id"],
            [
                "cleaning_areas.organization_id",
                "cleaning_areas.office_id",
                "cleaning_areas.id",
            ],
            name="fk_cleaning_area_assignments_area",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "office_id", "roster_assignment_id"],
            [
                "roster_assignments.organization_id",
                "roster_assignments.office_id",
                "roster_assignments.id",
            ],
            name="fk_cleaning_area_assignments_roster",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "supervisor_employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_cleaning_area_assignments_supervisor",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="fk_cleaning_area_assignments_created_by_users",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_cleaning_area_assignments"),
        sa.UniqueConstraint(
            "roster_assignment_id",
            "cleaning_area_id",
            name="uq_cleaning_area_assignments_roster_area",
        ),
        sa.UniqueConstraint(
            "organization_id", "id", name="uq_cleaning_area_assignments_org_id"
        ),
        sa.CheckConstraint(
            "planned_end > planned_start", name="ck_cleaning_area_assignments_window"
        ),
        sa.CheckConstraint(
            "sequence >= 0", name="ck_cleaning_area_assignments_sequence"
        ),
        sa.CheckConstraint(
            "status IN ('active','inactive')",
            name="ck_cleaning_area_assignments_status",
        ),
    )
    op.create_index(
        "ix_cleaning_area_assignments_organization_id",
        "cleaning_area_assignments",
        ["organization_id"],
    )
    op.create_index(
        "ix_cleaning_area_assignments_office_id",
        "cleaning_area_assignments",
        ["office_id"],
    )
    op.create_index(
        "ix_cleaning_area_assignments_cleaning_area_id",
        "cleaning_area_assignments",
        ["cleaning_area_id"],
    )
    op.create_index(
        "ix_cleaning_area_assignments_roster_assignment_id",
        "cleaning_area_assignments",
        ["roster_assignment_id"],
    )
    op.create_index(
        "ix_cleaning_area_assignments_org_office_status",
        "cleaning_area_assignments",
        ["organization_id", "office_id", "status"],
    )

    op.create_table(
        "cleaning_activities",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("area_assignment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("activity_type", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="submitted", nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("idempotency_key", sa.String(length=100), nullable=False),
        sa.Column("resolved_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_cleaning_activities_organization_id_organizations",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "area_assignment_id"],
            ["cleaning_area_assignments.organization_id", "cleaning_area_assignments.id"],
            name="fk_cleaning_activities_area_assignment",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name="fk_cleaning_activities_actor_user_id_users",
        ),
        sa.ForeignKeyConstraint(
            ["resolved_by"],
            ["users.id"],
            name="fk_cleaning_activities_resolved_by_users",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_cleaning_activities"),
        sa.UniqueConstraint(
            "area_assignment_id",
            "idempotency_key",
            name="uq_cleaning_activities_assignment_idem",
        ),
        sa.CheckConstraint(
            "activity_type IN ('checklist','material','issue','inspection')",
            name="ck_cleaning_activities_type",
        ),
        sa.CheckConstraint(
            "status IN ('submitted','open','acknowledged','resolved')",
            name="ck_cleaning_activities_status",
        ),
    )
    op.create_index(
        "ix_cleaning_activities_organization_id", "cleaning_activities", ["organization_id"]
    )
    op.create_index(
        "ix_cleaning_activities_area_assignment_id",
        "cleaning_activities",
        ["area_assignment_id"],
    )
    op.create_index(
        "ix_cleaning_activities_org_type_created",
        "cleaning_activities",
        ["organization_id", "activity_type", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_cleaning_activities_org_type_created", table_name="cleaning_activities")
    op.drop_index("ix_cleaning_activities_area_assignment_id", table_name="cleaning_activities")
    op.drop_index("ix_cleaning_activities_organization_id", table_name="cleaning_activities")
    op.drop_table("cleaning_activities")
    op.drop_index(
        "ix_cleaning_area_assignments_org_office_status",
        table_name="cleaning_area_assignments",
    )
    op.drop_index(
        "ix_cleaning_area_assignments_roster_assignment_id",
        table_name="cleaning_area_assignments",
    )
    op.drop_index(
        "ix_cleaning_area_assignments_cleaning_area_id",
        table_name="cleaning_area_assignments",
    )
    op.drop_index(
        "ix_cleaning_area_assignments_office_id",
        table_name="cleaning_area_assignments",
    )
    op.drop_index(
        "ix_cleaning_area_assignments_organization_id",
        table_name="cleaning_area_assignments",
    )
    op.drop_table("cleaning_area_assignments")
    op.drop_index("ix_cleaning_areas_office_id", table_name="cleaning_areas")
    op.drop_index("ix_cleaning_areas_organization_id", table_name="cleaning_areas")
    op.drop_table("cleaning_areas")
    op.drop_constraint(
        "uq_roster_assignments_org_office_id",
        "roster_assignments",
        type_="unique",
    )
