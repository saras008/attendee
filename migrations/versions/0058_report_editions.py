"""Versioned reports and durable download queue."""
from alembic import op

revision = "0058_report_editions"
down_revision = "0057_report_assignments"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE report_editions (
            id uuid PRIMARY KEY, office_id uuid NOT NULL REFERENCES offices(id),
            start date NOT NULL, "end" date NOT NULL, payroll boolean NOT NULL,
            revision integer NOT NULL, state varchar(20) NOT NULL,
            history json NOT NULL, snapshot json NOT NULL,
            CONSTRAINT uq_report_revision UNIQUE (office_id, start, "end", payroll, revision),
            CONSTRAINT ck_report_editions_report_period CHECK ("end" >= start AND revision > 0)
        )
    """)
    op.create_index("ix_report_editions_office_id", "report_editions", ["office_id"])
    op.execute("""
        CREATE TABLE report_files (
            id uuid PRIMARY KEY, office_id uuid NOT NULL REFERENCES offices(id),
            requester uuid NOT NULL REFERENCES users(id), edition_id uuid REFERENCES report_editions(id),
            start date NOT NULL, "end" date NOT NULL, kind varchar(8) NOT NULL, state varchar(20) NOT NULL,
            created timestamptz NOT NULL, started timestamptz, expires timestamptz,
            content bytea, source_state varchar(20), employee_scope json NOT NULL
        )
    """)
    op.create_index("ix_report_files_requester", "report_files", ["requester"])
    op.create_index("ix_report_files_state", "report_files", ["state"])


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT FROM report_editions) OR EXISTS (SELECT FROM report_files)
        THEN RAISE EXCEPTION 'Archive report editions and file history before rollback';
        END IF;
    END $$""")
    op.drop_table("report_files")
    op.drop_table("report_editions")

