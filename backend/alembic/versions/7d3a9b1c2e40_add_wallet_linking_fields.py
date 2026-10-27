"""Add wallet linking fields to users.

Revision ID: 7d3a9b1c2e40
Revises: ab2201e57062
Create Date: 2026-10-26
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "7d3a9b1c2e40"
down_revision: Union[str, Sequence[str], None] = "ab2201e57062"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("wallet_address", sa.String(length=42), nullable=True))
    op.add_column("users", sa.Column("wallet_challenge_message", sa.String(length=600), nullable=True))
    op.add_column("users", sa.Column("wallet_challenge_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_users_wallet_address", "users", ["wallet_address"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_users_wallet_address", table_name="users")
    op.drop_column("users", "wallet_challenge_expires_at")
    op.drop_column("users", "wallet_challenge_message")
    op.drop_column("users", "wallet_address")
