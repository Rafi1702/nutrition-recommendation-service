"""Require integer heights on user profiles.

Revision ID: 91f2c0a6d4e8
Revises: f2a6d9c8b731
Create Date: 2026-12-09

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "91f2c0a6d4e8"
down_revision: Union[str, Sequence[str], None] = "f2a6d9c8b731"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    connection = op.get_bind()
    null_heights = connection.scalar(
        sa.text("SELECT COUNT(*) FROM user_profile WHERE height IS NULL")
    )
    if null_heights:
        raise RuntimeError(
            f"Cannot require user_profile.height: {null_heights} profile(s) have no height. "
            "Provide integer heights for these profiles before retrying this migration."
        )

    connection.execute(
        sa.text(
            "UPDATE user_profile SET height = CAST(ROUND(height) AS INTEGER)"
        )
    )
    with op.batch_alter_table("user_profile") as batch_op:
        batch_op.alter_column(
            "height",
            existing_type=sa.Float(),
            type_=sa.Integer(),
            existing_nullable=True,
            nullable=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("user_profile") as batch_op:
        batch_op.alter_column(
            "height",
            existing_type=sa.Integer(),
            type_=sa.Float(),
            existing_nullable=False,
            nullable=True,
        )
