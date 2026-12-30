"""Separate verified personal bindings from legacy device IDs."""
from alembic import op
import sqlalchemy as sa

revision = "0060_device_sessions"
down_revision = "0059_personnel_exports"


def upgrade():
    op.add_column("users", sa.Column("binding_migrated_at", sa.DateTime(timezone=True)))
    op.execute("""
        CREATE TABLE installation_keys (
            id UUID NOT NULL,
            organization_id UUID NOT NULL,
            installation_hash VARCHAR(128) NOT NULL,
            fingerprint VARCHAR(128) NOT NULL,
            public_key BYTEA NOT NULL,
            assurance VARCHAR(32) NOT NULL,
            purpose VARCHAR(16) NOT NULL,
            CONSTRAINT pk_installation_keys PRIMARY KEY (id),
            CONSTRAINT uq_installation_hash UNIQUE (organization_id, installation_hash),
            CONSTRAINT uq_installation_fingerprint UNIQUE (organization_id, fingerprint),
            CONSTRAINT uq_installation_purpose UNIQUE (organization_id, id, purpose),
            CONSTRAINT ck_installation_purpose CHECK (purpose IN ('personal','kiosk')),
            CONSTRAINT fk_installation_keys_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id)
        )
    """)
    op.execute("""
        CREATE TABLE personal_bindings (
            id UUID NOT NULL,
            organization_id UUID NOT NULL,
            user_id UUID NOT NULL,
            employee_id UUID NOT NULL,
            key_id UUID NOT NULL,
            purpose VARCHAR(16) DEFAULT 'personal' NOT NULL,
            state VARCHAR(16) NOT NULL,
            activated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            suspended_at TIMESTAMP WITH TIME ZONE,
            ended_at TIMESTAMP WITH TIME ZONE,
            actor_id UUID NOT NULL,
            reason TEXT NOT NULL,
            CONSTRAINT pk_personal_bindings PRIMARY KEY (id),
            CONSTRAINT fk_personal_bindings_organization_id_users FOREIGN KEY(organization_id, user_id) REFERENCES users (organization_id, id),
            CONSTRAINT fk_personal_bindings_organization_id_employees FOREIGN KEY(organization_id, employee_id) REFERENCES employees (organization_id, id),
            CONSTRAINT fk_personal_bindings_organization_id_installation_keys FOREIGN KEY(organization_id, key_id, purpose) REFERENCES installation_keys (organization_id, id, purpose),
            CONSTRAINT uq_binding_owner UNIQUE (user_id, id),
            CONSTRAINT ck_binding_personal CHECK (purpose = 'personal'),
            CONSTRAINT ck_binding_lifecycle CHECK ((state = 'active' AND suspended_at IS NULL AND ended_at IS NULL) OR (state = 'suspended' AND suspended_at IS NOT NULL AND ended_at IS NULL) OR (state IN ('revoked','replaced') AND ended_at IS NOT NULL)),
            CONSTRAINT fk_personal_bindings_actor_id_users FOREIGN KEY(actor_id) REFERENCES users (id)
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_open_binding_employee_id ON personal_bindings (organization_id, employee_id) WHERE ended_at IS NULL
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_open_binding_key_id ON personal_bindings (organization_id, key_id) WHERE ended_at IS NULL
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_open_binding_user_id ON personal_bindings (organization_id, user_id) WHERE ended_at IS NULL
    """)
    op.add_column("refresh_tokens", sa.Column("audience", sa.String(16)))
    op.add_column("refresh_tokens", sa.Column("binding_id", sa.UUID()))
    op.create_index("ix_refresh_tokens_binding_id", "refresh_tokens", ["binding_id"])
    op.create_foreign_key("fk_refresh_binding_owner", "refresh_tokens", "personal_bindings",
                          ["user_id", "binding_id"], ["user_id", "id"])
    op.create_check_constraint("ck_refresh_audience", "refresh_tokens",
        "(audience IS NULL AND binding_id IS NULL) OR (audience IS NOT NULL AND user_device_id IS NULL AND ((audience = 'web' AND binding_id IS NULL) OR (audience = 'mobile' AND binding_id IS NOT NULL)))")
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM user_devices WHERE status='active'
                   GROUP BY organization_id, device_id_hash HAVING count(*) > 1)
        OR EXISTS (SELECT 1 FROM user_devices WHERE status='active'
                   GROUP BY organization_id, user_id HAVING count(*) > 1)
        THEN RAISE WARNING 'Legacy device conflicts detected. Review before migration.';
        END IF;
    END $$""")


def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT FROM installation_keys)
        OR EXISTS (SELECT FROM users WHERE binding_migrated_at IS NOT NULL)
        OR EXISTS (SELECT FROM refresh_tokens WHERE audience IS NOT NULL)
        THEN RAISE EXCEPTION 'Retain verified device and session data. Roll back application only.';
        END IF;
    END $$""")
    op.drop_column("refresh_tokens", "binding_id")
    op.drop_column("refresh_tokens", "audience")
    op.drop_table("personal_bindings")
    op.drop_table("installation_keys")
    op.drop_column("users", "binding_migrated_at")
