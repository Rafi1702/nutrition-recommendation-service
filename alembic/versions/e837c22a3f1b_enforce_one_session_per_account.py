"""Enforce one refresh session per account.

Revision ID: e837c22a3f1b
Revises: d9a321c43f7b
Create Date: 2026-10-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e837c22a3f1b"
down_revision: Union[str, Sequence[str], None] = "d9a321c43f7b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM user_sessions "
            "WHERE id NOT IN "
            "(SELECT MAX(id) FROM user_sessions GROUP BY user_id)"
        )
    )
    op.create_index(
        "uq_user_sessions_user_id",
        "user_sessions",
        ["user_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_user_sessions_user_id", table_name="user_sessions")