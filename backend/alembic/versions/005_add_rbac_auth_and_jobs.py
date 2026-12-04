"""Add RBAC user columns, refresh_tokens, password_reset_tokens, and background_jobs

Revision ID: 005
Revises: 004
Create Date: 2026-12-04

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "005_rbac_auth_jobs"
down_revision: Union[str, None] = "004_add_conversational_soil_economics_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing_user_cols = {c["name"] for c in insp.get_columns("users")}
    existing_tables = set(insp.get_table_names())

    with op.batch_alter_table("users") as batch_op:
        if "mobile_number" not in existing_user_cols:
            batch_op.add_column(sa.Column("mobile_number", sa.String(length=20), nullable=True))
            batch_op.create_index("ix_users_mobile_number", ["mobile_number"], unique=True)
        if "is_verified" not in existing_user_cols:
            batch_op.add_column(sa.Column("is_verified", sa.Boolean(), server_default=sa.false(), nullable=False))
        if "failed_login_attempts" not in existing_user_cols:
            batch_op.add_column(sa.Column("failed_login_attempts", sa.Integer(), server_default="0", nullable=False))
        if "locked_until" not in existing_user_cols:
            batch_op.add_column(sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))
        if "last_login_at" not in existing_user_cols:
            batch_op.add_column(sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))

    if "refresh_tokens" not in existing_tables:
        op.create_table(
            "refresh_tokens",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("token_hash", sa.String(length=128), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("revoked", sa.Boolean(), server_default=sa.false(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
        op.create_index("ix_refresh_tokens_token_hash", "refresh_tokens", ["token_hash"], unique=True)

    if "password_reset_tokens" not in existing_tables:
        op.create_table(
            "password_reset_tokens",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("token_hash", sa.String(length=128), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used", sa.Boolean(), server_default=sa.false(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"])
        op.create_index("ix_password_reset_tokens_token_hash", "password_reset_tokens", ["token_hash"], unique=True)

    if "background_jobs" not in existing_tables:
        op.create_table(
            "background_jobs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("job_type", sa.String(length=80), nullable=False),
            sa.Column("status", sa.String(length=32), server_default="PENDING", nullable=False),
            sa.Column("triggered_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("summary", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_background_jobs_job_type", "background_jobs", ["job_type"])
        op.create_index("ix_background_jobs_status", "background_jobs", ["status"])


def downgrade() -> None:
    op.drop_table("background_jobs")
    op.drop_table("password_reset_tokens")
    op.drop_table("refresh_tokens")
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_index("ix_users_mobile_number")
        batch_op.drop_column("last_login_at")
        batch_op.drop_column("locked_until")
        batch_op.drop_column("failed_login_attempts")
        batch_op.drop_column("is_verified")
        batch_op.drop_column("mobile_number")
