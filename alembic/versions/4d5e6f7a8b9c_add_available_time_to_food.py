"""Add available time to food.

Revision ID: 4d5e6f7a8b9c
Revises: 91f2c0a6d4e8
Create Date: 2026-12-12

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4d5e6f7a8b9c"
down_revision: Union[str, Sequence[str], None] = "91f2c0a6d4e8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


available_times_enum = sa.Enum(
    "morning",
    "afternoon",
    "evening",
    "anytime",
    name="availabletimes",
    native_enum=False,
    create_constraint=True,
)


def upgrade() -> None:
    with op.batch_alter_table("foods") as batch_op:
        batch_op.add_column(
            sa.Column(
                "available_time",
                available_times_enum,
                nullable=False,
                server_default="anytime",
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("foods") as batch_op:
        batch_op.drop_constraint("availabletimes", type_="check")
        batch_op.drop_column("available_time")
