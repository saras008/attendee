"""Support draft patrol routes before activation."""

from alembic import op

revision = "0043_patrol_route_draft"
down_revision = "0042_patrol_rounds"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_patrol_routes_status", "patrol_routes", type_="check")
    op.create_check_constraint("ck_patrol_routes_status", "patrol_routes", "status IN ('draft','active','archived')")


def downgrade():
    op.execute("UPDATE patrol_routes SET status = 'archived' WHERE status = 'draft'")
    op.drop_constraint("ck_patrol_routes_status", "patrol_routes", type_="check")
    op.create_check_constraint("ck_patrol_routes_status", "patrol_routes", "status IN ('active','archived')")
