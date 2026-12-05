"""add expected_harvest_date, diagnosis trend fields, and notification_preferences

Revision ID: 008_farm_intelligence
Revises: 007_mfa_secret
Create Date: 2026-12-05 22:42:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "008_farm_intelligence"
down_revision: Union[str, None] = "007_mfa_secret"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(bind, table_name: str) -> bool:
    return sa.inspect(bind).has_table(table_name)


def _column_exists(bind, table_name: str, column_name: str) -> bool:
    if not _table_exists(bind, table_name):
        return False
    return column_name in [c["name"] for c in sa.inspect(bind).get_columns(table_name)]


def upgrade() -> None:
    bind = op.get_bind()

    if not _column_exists(bind, "crop_cycles", "expected_harvest_date"):
        with op.batch_alter_table("crop_cycles") as batch_op:
            batch_op.add_column(sa.Column("expected_harvest_date", sa.Date(), nullable=True))

    with op.batch_alter_table("diagnoses") as batch_op:
        if not _column_exists(bind, "diagnoses", "treatment_applied"):
            batch_op.add_column(sa.Column("treatment_applied", sa.String(length=255), nullable=True))
        if not _column_exists(bind, "diagnoses", "health_trend"):
            batch_op.add_column(
                sa.Column("health_trend", sa.String(length=32), nullable=False, server_default="not_evaluated")
            )
        if not _column_exists(bind, "diagnoses", "follow_up_notes"):
            batch_op.add_column(sa.Column("follow_up_notes", sa.Text(), nullable=True))

    if not _table_exists(bind, "notification_preferences"):
        op.create_table(
            "notification_preferences",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("weather_alerts_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("crop_reminders_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("follow_up_reminders_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("advisory_updates_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
        )
        op.create_index("ix_notification_preferences_id", "notification_preferences", ["id"])
        op.create_index("ix_notification_preferences_user_id", "notification_preferences", ["user_id"], unique=True)


def downgrade() -> None:
    bind = op.get_bind()
    if _table_exists(bind, "notification_preferences"):
        op.drop_table("notification_preferences")
    with op.batch_alter_table("diagnoses") as batch_op:
        for col in ("follow_up_notes", "health_trend", "treatment_applied"):
            if _column_exists(bind, "diagnoses", col):
                batch_op.drop_column(col)
    if _column_exists(bind, "crop_cycles", "expected_harvest_date"):
        with op.batch_alter_table("crop_cycles") as batch_op:
            batch_op.drop_column("expected_harvest_date")
