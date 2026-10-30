"""Create allergens keywords table.

Revision ID: 3f7c9a2d1b6e
Revises: 1b4dfb457a77
Create Date: 2026-10-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "3f7c9a2d1b6e"
down_revision: Union[str, Sequence[str], None] = "1b4dfb457a77"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "allergens_keywords",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("allergen_id", sa.Integer(), nullable=False),
        sa.Column("keyword", sa.String(length=255), nullable=False),
        sa.ForeignKeyConstraint(
            ["allergen_id"], ["allergens.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_allergens_keywords_id", "allergens_keywords", ["id"])
    op.create_index(
        "ix_allergens_keywords_allergen_id",
        "allergens_keywords",
        ["allergen_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_allergens_keywords_allergen_id", table_name="allergens_keywords"
    )
    op.drop_index("ix_allergens_keywords_id", table_name="allergens_keywords")
    op.drop_table("allergens_keywords")
