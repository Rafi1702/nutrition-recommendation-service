"""create allergens table

Revision ID: 1b4dfb457a77
Revises: 4c8cc6b4ad87
Create Date: 2026-10-29 18:14:34.439484

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1b4dfb457a77'
down_revision: Union[str, Sequence[str], None] = '4c8cc6b4ad87'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "allergens",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_allergens_id", "allergens", ["id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_allergens_id", table_name="allergens")
    op.drop_table("allergens")
