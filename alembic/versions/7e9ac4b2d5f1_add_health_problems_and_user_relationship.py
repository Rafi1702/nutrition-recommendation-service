"""Add health problems and user relationship.

Revision ID: 7e9ac4b2d5f1
Revises: 6a7b8c9d0e1f
Create Date: 2026-12-13

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7e9ac4b2d5f1"
down_revision: Union[str, Sequence[str], None] = "6a7b8c9d0e1f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


health_severity_enum = sa.Enum(
    "mild",
    "moderate",
    "severe",
    name="health_severity",
    native_enum=False,
    create_constraint=True,
)


def upgrade() -> None:
    op.create_table(
        "health_problems",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=30), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "severity",
            health_severity_enum,
            server_default="mild",
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    op.create_table(
        "user_health_problems",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("health_problem_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["health_problem_id"],
            ["health_problems.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user_profile.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_user_health_problems_id",
        "user_health_problems",
        ["id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_user_health_problems_id",
        table_name="user_health_problems",
    )
    op.drop_table("user_health_problems")
    op.drop_table("health_problems")
