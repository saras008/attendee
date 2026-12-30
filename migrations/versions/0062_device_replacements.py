"""Candidate-bound replacement decisions and device activity."""
from alembic import op
import sqlalchemy as sa

revision = "0062_device_replacements"
down_revision = "0061_device_challenges"


def upgrade():
    op.add_column("refresh_tokens", sa.Column("mfa_at", sa.DateTime(timezone=True)))
    op.add_column("refresh_tokens", sa.Column("mfa_method", sa.String(32)))
    op.add_column("installation_keys", sa.Column("model", sa.String(80)))
    op.add_column("installation_keys", sa.Column("os_version", sa.String(40)))
    op.add_column("installation_keys", sa.Column("app_version", sa.String(40)))
    op.add_column("installation_keys", sa.Column("last_seen_at", sa.DateTime(timezone=True)))
    op.execute("""
CREATE TABLE device_replacements (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    user_id UUID NOT NULL,
    employee_id UUID NOT NULL,
    prior_id UUID NOT NULL,
    prior_state VARCHAR(16) NOT NULL,
    token_version INTEGER NOT NULL,
    fingerprint VARCHAR(64) NOT NULL,
    installation_hash VARCHAR(64) NOT NULL,
    verification_id UUID NOT NULL,
    kind VARCHAR(16) NOT NULL,
    state VARCHAR(16) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    decided_by UUID,
    reason TEXT,
    redeemed_at TIMESTAMP WITH TIME ZONE,
    CONSTRAINT pk_device_replacements PRIMARY KEY (id),
    CONSTRAINT fk_device_replacements_organization_id_users FOREIGN KEY(organization_id, user_id) REFERENCES users (organization_id, id),
    CONSTRAINT fk_device_replacements_organization_id_employees FOREIGN KEY(organization_id, employee_id) REFERENCES employees (organization_id, id),
    CONSTRAINT fk_device_replacements_user_id_personal_bindings FOREIGN KEY(user_id, prior_id) REFERENCES personal_bindings (user_id, id),
    CHECK (kind IN ('transfer','recovery') AND state IN ('pending','approved','denied','cancelled','redeemed')),
    CHECK (kind != 'recovery' OR decided_by IS NULL OR decided_by != user_id),
    CONSTRAINT fk_device_replacements_verification_id_biometric_verifi_8252 FOREIGN KEY(verification_id) REFERENCES biometric_verification_attempts (id),
    CONSTRAINT fk_device_replacements_decided_by_users FOREIGN KEY(decided_by) REFERENCES users (id)
)
""")
    op.execute("CREATE INDEX ix_device_replacement_owner ON device_replacements (organization_id, user_id, created_at) ")


def downgrade():
    op.drop_table("device_replacements")
    for name in ("model", "os_version", "app_version", "last_seen_at"):
        op.drop_column("installation_keys", name)
    for name in ("mfa_at", "mfa_method"):
        op.drop_column("refresh_tokens", name)
