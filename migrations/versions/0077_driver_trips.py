"""Driver orders, journeys and active vehicle reservations."""
from alembic import op

revision = "0077_driver_trips"
down_revision = "0076_driver_duties"


def contracts(lines):
    op.drop_constraint("ck_client_service_contracts_service_line", "client_service_contracts", type_="check")
    op.create_check_constraint("ck_client_service_contracts_service_line", "client_service_contracts",
                               f"service_line IN ({lines})")


def upgrade():
    contracts("'security','cleaning','manpower','driver'")
    op.execute("""CREATE TABLE driver_orders (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    employee_id UUID NOT NULL,
    office_id UUID NOT NULL,
    contract_id UUID,
    created_by UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    status VARCHAR(20) NOT NULL,
    route JSON NOT NULL,
    history JSON NOT NULL,
    CONSTRAINT pk_driver_orders PRIMARY KEY (id),
    CONSTRAINT fk_driver_orders_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id),
    CONSTRAINT fk_driver_orders_employee_id_employees FOREIGN KEY(employee_id) REFERENCES employees (id),
    CONSTRAINT fk_driver_orders_office_id_offices FOREIGN KEY(office_id) REFERENCES offices (id),
    CONSTRAINT fk_driver_orders_contract_id_client_service_contracts FOREIGN KEY(contract_id) REFERENCES client_service_contracts (id),
    CONSTRAINT fk_driver_orders_created_by_users FOREIGN KEY(created_by) REFERENCES users (id)
)""")
    op.execute("""CREATE INDEX ix_driver_orders_employee_id ON driver_orders (employee_id)""")
    op.execute("""CREATE TABLE driver_trips (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    employee_id UUID NOT NULL,
    attendance_id UUID NOT NULL,
    office_id UUID NOT NULL,
    contract_id UUID,
    vehicle_id UUID NOT NULL,
    order_id UUID,
    previous_id UUID,
    route JSON NOT NULL,
    status VARCHAR(20) NOT NULL,
    started_at TIMESTAMP WITH TIME ZONE NOT NULL,
    ended_at TIMESTAMP WITH TIME ZONE,
    start_km INTEGER NOT NULL,
    end_km INTEGER,
    events JSON NOT NULL,
    flags JSON NOT NULL,
    start_photo BYTEA NOT NULL,
    end_photo BYTEA,
    signature BYTEA,
    CONSTRAINT pk_driver_trips PRIMARY KEY (id),
    CONSTRAINT ck_driver_trip_km CHECK (start_km >= 0 AND end_km >= start_km),
    CONSTRAINT ck_driver_trip_state CHECK ((status IN ('driving','waiting') AND ended_at IS NULL) OR (status IN ('completed','interrupted') AND ended_at IS NOT NULL)),
    CONSTRAINT fk_driver_trips_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id),
    CONSTRAINT fk_driver_trips_employee_id_employees FOREIGN KEY(employee_id) REFERENCES employees (id),
    CONSTRAINT fk_driver_trips_attendance_id_attendance_records FOREIGN KEY(attendance_id) REFERENCES attendance_records (id),
    CONSTRAINT fk_driver_trips_office_id_offices FOREIGN KEY(office_id) REFERENCES offices (id),
    CONSTRAINT fk_driver_trips_contract_id_client_service_contracts FOREIGN KEY(contract_id) REFERENCES client_service_contracts (id),
    CONSTRAINT fk_driver_trips_vehicle_id_driver_vehicles FOREIGN KEY(vehicle_id) REFERENCES driver_vehicles (id),
    CONSTRAINT uq_driver_trips_order_id UNIQUE (order_id),
    CONSTRAINT fk_driver_trips_order_id_driver_orders FOREIGN KEY(order_id) REFERENCES driver_orders (id),
    CONSTRAINT uq_driver_trips_previous_id UNIQUE (previous_id),
    CONSTRAINT fk_driver_trips_previous_id_driver_trips FOREIGN KEY(previous_id) REFERENCES driver_trips (id)
)""")
    op.execute("""CREATE INDEX ix_driver_trips_attendance_id ON driver_trips (attendance_id)""")
    op.execute("""CREATE UNIQUE INDEX uq_open_driver_trip ON driver_trips (employee_id) WHERE ended_at IS NULL""")
    op.execute("""CREATE UNIQUE INDEX uq_open_vehicle_trip ON driver_trips (vehicle_id) WHERE ended_at IS NULL""")


def downgrade():
    op.drop_table("driver_trips")
    op.drop_table("driver_orders")
    contracts("'security','cleaning','manpower'")
