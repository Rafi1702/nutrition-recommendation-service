"""change the type of nutrition ;5Bcolumn

Revision ID: fabbd1a5fab2
Revises: c27b9fb115d0
Create Date: 2026-09-17 19:43:06.247597

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fabbd1a5fab2'
down_revision: Union[str, Sequence[str], None] = 'c27b9fb115d0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('foods', schema=None) as batch_op:
        batch_op.alter_column(
            'carbs',
            existing_type=sa.INTEGER(),
            type_=sa.Float(),
            existing_nullable=False,
        )
        batch_op.alter_column(
            'protein',
            existing_type=sa.INTEGER(),
            type_=sa.Float(),
            existing_nullable=False,
        )
        batch_op.alter_column(
            'fat',
            existing_type=sa.INTEGER(),
            type_=sa.Float(),
            existing_nullable=False,
        )
        batch_op.alter_column(
            'water',
            existing_type=sa.INTEGER(),
            type_=sa.Float(),
            existing_nullable=False,
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('foods', schema=None) as batch_op:
        batch_op.alter_column(
            'water',
            existing_type=sa.Float(),
            type_=sa.INTEGER(),
            existing_nullable=False,
        )
        batch_op.alter_column(
            'fat',
            existing_type=sa.Float(),
            type_=sa.INTEGER(),
            existing_nullable=False,
        )
        batch_op.alter_column(
            'protein',
            existing_type=sa.Float(),
            type_=sa.INTEGER(),
            existing_nullable=False,
        )
        batch_op.alter_column(
            'carbs',
            existing_type=sa.Float(),
            type_=sa.INTEGER(),
            existing_nullable=False,
        )
