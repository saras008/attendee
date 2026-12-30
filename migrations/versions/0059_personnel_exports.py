"""Preserve the authorized location set for queued personnel exports."""
from alembic import op
import sqlalchemy as sa

revision = "0059_personnel_exports"
down_revision = "0058_report_editions"


def upgrade():
    op.add_column("report_files", sa.Column("personnel_options", sa.JSON(), nullable=True))
    op.alter_column("report_files", "office_id", nullable=True)


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT FROM report_files WHERE personnel_options IS NOT NULL)
        THEN RAISE EXCEPTION 'Archive personnel exports before rollback';
        END IF;
    END $$""")
    op.alter_column("report_files", "office_id", nullable=False)
    op.drop_column("report_files", "personnel_options")
