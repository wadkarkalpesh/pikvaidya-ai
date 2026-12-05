"""add mfa_secret column to users

Revision ID: 007_mfa_secret
Revises: 006_google_oauth
Create Date: 2026-12-05 19:20:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "007_mfa_secret"
down_revision: Union[str, None] = "006_google_oauth"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _column_exists(bind, table_name: str, column_name: str) -> bool:
    if not sa.inspect(bind).has_table(table_name):
        return False
    return column_name in [c["name"] for c in sa.inspect(bind).get_columns(table_name)]


def upgrade() -> None:
    bind = op.get_bind()
    if not _column_exists(bind, "users", "mfa_secret"):
        with op.batch_alter_table("users") as batch_op:
            batch_op.add_column(sa.Column("mfa_secret", sa.String(length=64), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    if _column_exists(bind, "users", "mfa_secret"):
        with op.batch_alter_table("users") as batch_op:
            batch_op.drop_column("mfa_secret")
