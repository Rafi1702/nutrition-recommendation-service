"""Track consume portions and timestamps.

Revision ID: f2a6d9c8b731
Revises: 71a2c9e5d4b8
Create Date: 2026-11-01
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f2a6d9c8b731"
down_revision: Union[str, Sequence[str], None] = "71a2c9e5d4b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("consumes") as batch_op:
        batch_op.add_column(
            sa.Column(
                "portion_g",
                sa.Float(),
                nullable=False,
                server_default=sa.text("100.0"),
            )
        )
        batch_op.add_column(
            sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True)
        )

    with op.batch_alter_table("consumes") as batch_op:
        batch_op.alter_column("portion_g", server_default=None)


def downgrade() -> None:
    with op.batch_alter_table("consumes") as batch_op:
        batch_op.drop_column("consumed_at")
        batch_op.drop_column("portion_g")
