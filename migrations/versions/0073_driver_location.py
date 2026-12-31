"""Driver roster and per-duty location rule."""
import sqlalchemy as sa
from alembic import op

revision = "0073_driver_location"
down_revision = "0072_driver_service"


def replace_check(services):
    name = "ck_roster_posts_service_line"
    op.drop_constraint(name, "roster_posts", type_="check")
    op.create_check_constraint(name, "roster_posts", f"service_line IN ({services})")


def upgrade():
    op.add_column("roster_assignments", sa.Column("driver_location", sa.JSON()))
    replace_check("'security','cleaning','manpower','other','driver'")


def downgrade():
    replace_check("'security','cleaning','manpower','other'")
    op.drop_column("roster_assignments", "driver_location")
