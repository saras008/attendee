"""client companies and service contracts

Revision ID: 0014_client_companies
Revises: 0013_tenant_identity
Create Date: 2026-12-01
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0014_client_companies"
down_revision = "0013_tenant_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "client_companies",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name="fk_client_companies_organization_id_organizations"),
        sa.PrimaryKeyConstraint("id", name="pk_client_companies"),
        sa.UniqueConstraint("organization_id", "code", name="uq_client_companies_org_code"),
        sa.UniqueConstraint("organization_id", "id", name="uq_client_companies_org_id"),
        sa.CheckConstraint("status IN ('active','inactive')", name="ck_client_companies_status"),
    )
    op.create_index("ix_client_companies_organization_id", "client_companies", ["organization_id"])

    op.create_table(
        "client_company_users",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("client_company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(
            ["organization_id", "client_company_id"],
            ["client_companies.organization_id", "client_companies.id"],
            name="fk_client_company_users_company",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "user_id"],
            ["users.organization_id", "users.id"],
            name="fk_client_company_users_user",
        ),
        sa.PrimaryKeyConstraint("client_company_id", "user_id", name="pk_client_company_users"),
        sa.UniqueConstraint("user_id", name="uq_client_company_users_user"),
    )

    op.create_table(
        "client_service_contracts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("client_company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("office_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("service_line", sa.String(length=20), nullable=False),
        sa.Column("contract_reference", sa.String(length=100), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(
            ["organization_id", "client_company_id"],
            ["client_companies.organization_id", "client_companies.id"],
            name="fk_client_service_contracts_company",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "office_id"],
            ["offices.organization_id", "offices.id"],
            name="fk_client_service_contracts_office",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_client_service_contracts"),
        sa.UniqueConstraint(
            "client_company_id", "office_id", "service_line", "contract_reference",
            name="uq_client_service_contracts_identity",
        ),
        sa.CheckConstraint(
            "service_line IN ('security','cleaning','manpower')",
            name="ck_client_service_contracts_service_line",
        ),
        sa.CheckConstraint("status IN ('active','inactive')", name="ck_client_service_contracts_status"),
        sa.CheckConstraint(
            "end_date IS NULL OR end_date >= start_date",
            name="ck_client_service_contracts_dates",
        ),
    )
    op.create_index(
        "ix_client_service_contracts_client_company_id",
        "client_service_contracts",
        ["client_company_id"],
    )
    op.create_index(
        "ix_client_service_contracts_office_id",
        "client_service_contracts",
        ["office_id"],
    )
    op.create_index(
        "ix_client_service_contracts_active",
        "client_service_contracts",
        ["organization_id", "client_company_id", "office_id", "status"],
    )


def downgrade() -> None:
    op.drop_index("ix_client_service_contracts_active", table_name="client_service_contracts")
    op.drop_index("ix_client_service_contracts_office_id", table_name="client_service_contracts")
    op.drop_index("ix_client_service_contracts_client_company_id", table_name="client_service_contracts")
    op.drop_table("client_service_contracts")
    op.drop_table("client_company_users")
    op.drop_index("ix_client_companies_organization_id", table_name="client_companies")
    op.drop_table("client_companies")
