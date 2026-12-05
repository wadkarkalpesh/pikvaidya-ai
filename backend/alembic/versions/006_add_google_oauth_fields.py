"""add google oauth fields and oauth_state_tokens table

Revision ID: 006_google_oauth
Revises: 005_rbac_auth_jobs
Create Date: 2026-12-04 20:45:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "006_google_oauth"
down_revision: Union[str, None] = "005_rbac_auth_jobs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(bind, table_name: str) -> bool:
    return sa.inspect(bind).has_table(table_name)


def _column_exists(bind, table_name: str, column_name: str) -> bool:
    if not _table_exists(bind, table_name):
        return False
    cols = [c["name"] for c in sa.inspect(bind).get_columns(table_name)]
    return column_name in cols


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    with op.batch_alter_table("users") as batch_op:
        if not _column_exists(bind, "users", "google_sub"):
            batch_op.add_column(sa.Column("google_sub", sa.String(length=255), nullable=True))
            batch_op.create_index("ix_users_google_sub", ["google_sub"], unique=True)
        if not _column_exists(bind, "users", "auth_provider"):
            batch_op.add_column(
                sa.Column("auth_provider", sa.String(length=32), nullable=False, server_default="local")
            )
        if not _column_exists(bind, "users", "google_linked_at"):
            batch_op.add_column(sa.Column("google_linked_at", sa.DateTime(timezone=True), nullable=True))
        if not _column_exists(bind, "users", "mfa_enabled"):
            batch_op.add_column(
                sa.Column("mfa_enabled", sa.Boolean(), nullable=False, server_default=sa.false())
            )
        if dialect != "sqlite":
            batch_op.alter_column("password_hash", existing_type=sa.String(length=255), nullable=True)

    if not _table_exists(bind, "oauth_state_tokens"):
        op.create_table(
            "oauth_state_tokens",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("state_hash", sa.String(length=128), nullable=False),
            sa.Column("code_verifier", sa.String(length=128), nullable=False),
            sa.Column("redirect_uri", sa.String(length=512), nullable=False),
            sa.Column("flow_type", sa.String(length=24), nullable=False, server_default="login"),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_oauth_state_tokens_id", "oauth_state_tokens", ["id"])
        op.create_index("ix_oauth_state_tokens_state_hash", "oauth_state_tokens", ["state_hash"], unique=True)
        op.create_index("ix_oauth_state_tokens_user_id", "oauth_state_tokens", ["user_id"])


def downgrade() -> None:
    bind = op.get_bind()
    if _table_exists(bind, "oauth_state_tokens"):
        op.drop_table("oauth_state_tokens")
    with op.batch_alter_table("users") as batch_op:
        for col in ("mfa_enabled", "google_linked_at", "auth_provider", "google_sub"):
            if _column_exists(bind, "users", col):
                batch_op.drop_column(col)
