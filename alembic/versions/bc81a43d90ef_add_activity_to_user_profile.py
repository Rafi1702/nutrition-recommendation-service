"""Add activity level to user profiles.

Revision ID: bc81a43d90ef
Revises: 2e7ac21f14cd
Create Date: 2026-10-21

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "bc81a43d90ef"
down_revision: Union[str, Sequence[str], None] = "2e7ac21f14cd"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "user_profile",
        sa.Column(
            "activity",
            sa.String(),
            server_default="sedentary",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("user_profile", "activity")
