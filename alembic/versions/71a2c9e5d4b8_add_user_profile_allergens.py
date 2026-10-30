"""Add user profile allergen selections.

Revision ID: 71a2c9e5d4b8
Revises: 3f7c9a2d1b6e
Create Date: 2026-10-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "71a2c9e5d4b8"
down_revision: Union[str, Sequence[str], None] = "3f7c9a2d1b6e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_profile_allergens",
        sa.Column("user_profile_id", sa.Integer(), nullable=False),
        sa.Column("allergen_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_profile_id"], ["user_profile.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["allergen_id"], ["allergens.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_profile_id", "allergen_id"),
    )
    op.create_index(
        "ix_user_profile_allergens_allergen_id",
        "user_profile_allergens",
        ["allergen_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_user_profile_allergens_allergen_id",
        table_name="user_profile_allergens",
    )
    op.drop_table("user_profile_allergens")
