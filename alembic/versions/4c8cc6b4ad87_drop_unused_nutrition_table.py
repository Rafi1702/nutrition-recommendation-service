"""drop unused nutrition table

Revision ID: 4c8cc6b4ad87
Revises: 607551f91e93
Create Date: 2026-10-29 17:35:03.588786

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4c8cc6b4ad87'
down_revision: Union[str, Sequence[str], None] = '607551f91e93'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_index("ix_nutrition_name", table_name="nutrition")
    op.drop_index("ix_nutrition_id", table_name="nutrition")
    op.drop_table("nutrition")


def downgrade() -> None:
    op.create_table(
        "nutrition",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(), nullable=True),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("unit", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_nutrition_id", "nutrition", ["id"], unique=False)
    op.create_index("ix_nutrition_name", "nutrition", ["name"], unique=True)
