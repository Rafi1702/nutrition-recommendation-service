"""Replace consume eat_time with meal_type.

Revision ID: a4d7e1c9b230
Revises: e837c22a3f1b
Create Date: 2026-10-20

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a4d7e1c9b230"
down_revision: Union[str, Sequence[str], None] = "e837c22a3f1b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


meal_type_enum = sa.Enum(
    "1",
    "2",
    "3",
    name="mealtype",
    native_enum=False,
    create_constraint=True,
)


def upgrade() -> None:
    op.execute(
        """
        UPDATE consumes
        SET eat_time = CASE
            WHEN CAST(SUBSTR(eat_time, 12, 2) AS INTEGER) < 12 THEN '1'
            WHEN CAST(SUBSTR(eat_time, 12, 2) AS INTEGER) < 17 THEN '2'
            ELSE '3'
        END
        """
    )
    with op.batch_alter_table("consumes") as batch_op:
        batch_op.alter_column(
            "eat_time",
            new_column_name="meal_type",
            existing_type=sa.String(),
            type_=meal_type_enum,
            existing_nullable=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("consumes") as batch_op:
        batch_op.alter_column(
            "meal_type",
            new_column_name="eat_time",
            existing_type=meal_type_enum,
            type_=sa.String(),
            existing_nullable=False,
        )
    op.execute(
        """
        UPDATE consumes
        SET eat_time = CASE eat_time
            WHEN '1' THEN '2000-01-01T08:00:00Z'
            WHEN '2' THEN '2000-01-01T12:00:00Z'
            ELSE '2000-01-01T18:00:00Z'
        END
        """
    )