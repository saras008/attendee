"""Bound Driver capture permits and scoped SOS alerts."""
from alembic import op

revision = "0079_driver_offline"
down_revision = "0078_driver_reviews"


def upgrade():
    op.execute("""CREATE TABLE driver_permits (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    employee_id UUID NOT NULL,
    attendance_id UUID NOT NULL,
    binding_id UUID NOT NULL,
    issued_at TIMESTAMP WITH TIME ZONE NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    terms JSON NOT NULL,
    events JSON NOT NULL,
    digests JSON NOT NULL,
    start_photo BYTEA,
    state VARCHAR(16) NOT NULL,
    CONSTRAINT pk_driver_permits PRIMARY KEY (id),
    CONSTRAINT fk_driver_permits_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id),
    CONSTRAINT fk_driver_permits_employee_id_employees FOREIGN KEY(employee_id) REFERENCES employees (id),
    CONSTRAINT fk_driver_permits_attendance_id_attendance_records FOREIGN KEY(attendance_id) REFERENCES attendance_records (id),
    CONSTRAINT fk_driver_permits_binding_id_personal_bindings FOREIGN KEY(binding_id) REFERENCES personal_bindings (id)
)""")
    op.execute("""CREATE INDEX ix_driver_permits_employee_id ON driver_permits (employee_id)""")
    op.execute("""CREATE UNIQUE INDEX uq_driver_permit_live ON driver_permits (attendance_id, binding_id) WHERE state = 'issued'""")
    op.execute("""CREATE TABLE driver_alerts (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    employee_id UUID NOT NULL,
    office_id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    details JSON NOT NULL,
    status VARCHAR(20) NOT NULL,
    history JSON NOT NULL,
    CONSTRAINT pk_driver_alerts PRIMARY KEY (id),
    CONSTRAINT fk_driver_alerts_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id),
    CONSTRAINT fk_driver_alerts_employee_id_employees FOREIGN KEY(employee_id) REFERENCES employees (id),
    CONSTRAINT fk_driver_alerts_office_id_offices FOREIGN KEY(office_id) REFERENCES offices (id)
)""")


def downgrade():
    op.drop_table("driver_alerts")
    op.drop_table("driver_permits")
