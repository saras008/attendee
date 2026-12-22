"""Store independent versions of Cleaning photo evidence."""

from alembic import op

revision = "0048_cleaning_photo_activity"
down_revision = "0047_cleaning_standards"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_cleaning_activities_type", "cleaning_activities", type_="check")
    op.create_check_constraint("ck_cleaning_activities_type", "cleaning_activities",
                               "activity_type IN ('checklist','material','issue','inspection','photo')")


def downgrade():
    op.drop_constraint("ck_cleaning_activities_type", "cleaning_activities", type_="check")
    op.execute("UPDATE cleaning_activities SET activity_type = 'material' WHERE activity_type = 'photo'")
    op.create_check_constraint("ck_cleaning_activities_type", "cleaning_activities",
                               "activity_type IN ('checklist','material','issue','inspection')")
