"""Add height to user profiles.

Revision ID: 2e7ac21f14cd
Revises: a4d7e1c9b230
Create Date: 2026-10-21

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "2e7ac21f14cd"
down_revision: Union[str, Sequence[str], None] = "a4d7e1c9b230"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("user_profile", sa.Column("height", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("user_profile", "height")
