"""Site security records and visit controls."""

from alembic import op

revision = "0120_security_services"
down_revision = "0119_operations_digest"
branch_labels = depends_on = None


def upgrade():
    op.execute(
        "ALTER TABLE visitor_logs ADD COLUMN vehicle varchar(24), ADD COLUMN badge varchar(24), ADD COLUMN admission varchar(24)"
    )
    op.drop_constraint("ck_patrol_route_skips_reason", "patrol_route_skips")
    op.create_check_constraint(
        "ck_patrol_route_skips_reason",
        "patrol_route_skips",
        "reason IN ('not_scanned','access_blocked','safety','other','technical')",
    )
    op.execute("""CREATE TABLE security_journal (
        id uuid PRIMARY KEY, office_id uuid NOT NULL, organization_id uuid NOT NULL,
        kind varchar(24) NOT NULL, subject uuid NOT NULL, version integer NOT NULL,
        actor_id uuid REFERENCES users(id), created_at timestamptz NOT NULL DEFAULT now(),
        details json NOT NULL,
        FOREIGN KEY (organization_id,office_id) REFERENCES offices(organization_id,id),
        CONSTRAINT uq_security_version UNIQUE (office_id,kind,subject,version)
    )""")
    op.create_index("ix_security_history", "security_journal", ["office_id", "kind", "created_at"])


def downgrade():
    op.execute("""DO $$ BEGIN
      IF EXISTS(SELECT FROM security_journal)
        OR EXISTS(SELECT FROM visitor_logs WHERE badge IS NOT NULL OR vehicle IS NOT NULL OR admission IS NOT NULL)
        OR EXISTS(SELECT FROM patrol_route_skips WHERE reason='technical')
      THEN RAISE EXCEPTION 'Preserve security history first'; END IF;
    END $$""")
    op.drop_table("security_journal")
    op.execute(
        "ALTER TABLE visitor_logs DROP COLUMN vehicle, DROP COLUMN badge, DROP COLUMN admission"
    )
    op.drop_constraint("ck_patrol_route_skips_reason", "patrol_route_skips")
    op.create_check_constraint(
        "ck_patrol_route_skips_reason",
        "patrol_route_skips",
        "reason IN ('not_scanned','access_blocked','safety','other')",
    )
