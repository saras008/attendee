"""WebAuthn, browser sessions and independent device alerts."""
from alembic import op
import sqlalchemy as sa

revision = "0063_web_security"
down_revision = "0062_device_replacements"


def upgrade():
    op.execute("""
    CREATE TABLE security_profiles (
        user_id UUID NOT NULL,
        organization_id UUID NOT NULL,
        verified_email VARCHAR(254) NOT NULL,
        verified_at TIMESTAMP WITH TIME ZONE NOT NULL,
        enrollment_hash VARCHAR(64),
        enrollment_until TIMESTAMP WITH TIME ZONE,
        credential BYTEA,
        credential_hash VARCHAR(64),
        registered_at TIMESTAMP WITH TIME ZONE,
        CONSTRAINT pk_security_profiles PRIMARY KEY (user_id),
        CONSTRAINT fk_security_profiles_organization_id_users FOREIGN KEY(organization_id, user_id) REFERENCES users (organization_id, id),
        CONSTRAINT uq_security_profiles_credential_hash UNIQUE (credential_hash)
    )
    """)
    op.execute("""
    CREATE TABLE web_challenges (
        id UUID NOT NULL,
        user_id UUID NOT NULL,
        organization_id UUID NOT NULL,
        scope VARCHAR(64) NOT NULL,
        state JSON NOT NULL,
        expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
        CONSTRAINT pk_web_challenges PRIMARY KEY (id),
        CONSTRAINT fk_web_challenges_organization_id_users FOREIGN KEY(organization_id, user_id) REFERENCES users (organization_id, id)
    )
    """)
    op.execute("""
    CREATE INDEX ix_web_challenges_expires_at ON web_challenges (expires_at)
    """)
    op.execute("""
    CREATE TABLE web_browsers (
        id UUID NOT NULL,
        user_id UUID NOT NULL,
        organization_id UUID NOT NULL,
        browser_hash VARCHAR(64) NOT NULL,
        label VARCHAR(64),
        trusted_until TIMESTAMP WITH TIME ZONE,
        last_login TIMESTAMP WITH TIME ZONE NOT NULL,
        CONSTRAINT pk_web_browsers PRIMARY KEY (id),
        CONSTRAINT fk_web_browsers_organization_id_users FOREIGN KEY(organization_id, user_id) REFERENCES users (organization_id, id),
        CONSTRAINT uq_web_browser_hash UNIQUE (user_id, browser_hash),
        CONSTRAINT uq_web_browsers_user_id UNIQUE (user_id, id)
    )
    """)
    op.execute("""
    CREATE TABLE device_notices (
        id UUID NOT NULL,
        organization_id UUID NOT NULL,
        user_id UUID NOT NULL,
        event_id UUID NOT NULL,
        action VARCHAR(64) NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE NOT NULL,
        due_at TIMESTAMP WITH TIME ZONE NOT NULL,
        delivered_at TIMESTAMP WITH TIME ZONE,
        attempts INTEGER NOT NULL,
        CONSTRAINT pk_device_notices PRIMARY KEY (id),
        CONSTRAINT fk_device_notices_organization_id_users FOREIGN KEY(organization_id, user_id) REFERENCES users (organization_id, id),
        CONSTRAINT uq_device_notices_event_id UNIQUE (event_id, user_id, action)
    )
    """)
    op.execute("""
    CREATE INDEX ix_device_notices_due_at ON device_notices (due_at)
    """)
    op.add_column("refresh_tokens", sa.Column("browser_id", sa.UUID()))
    op.create_foreign_key("fk_refresh_browser", "refresh_tokens", "web_browsers",
                          ["user_id", "browser_id"], ["user_id", "id"])
    op.create_check_constraint("ck_refresh_browser", "refresh_tokens",
                               "browser_id IS NULL OR (audience IS NOT NULL AND audience = 'web')")


def downgrade():
    op.execute("""
        DO $$ BEGIN
        IF EXISTS (SELECT FROM security_profiles) OR EXISTS (SELECT FROM device_notices)
            OR EXISTS (SELECT FROM web_browsers) THEN
            RAISE EXCEPTION 'Cannot discard enrolled accounts, session history or notices';
        END IF;
        END $$;
    """)
    op.drop_column("refresh_tokens", "browser_id")
    for name in ("device_notices", "web_browsers", "web_challenges", "security_profiles"):
        op.drop_table(name)
