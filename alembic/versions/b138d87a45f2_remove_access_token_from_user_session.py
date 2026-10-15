"""Remove access token from user sessions.

Revision ID: b138d87a45f2
Revises: 88aca6f95509
Create Date: 2026-10-14

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b138d87a45f2"
down_revision: Union[str, Sequence[str], None] = "88aca6f95509"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("user_sessions") and "access_token" in {
        column["name"] for column in inspector.get_columns("user_sessions")
    }:
        with op.batch_alter_table("user_sessions") as batch_op:
            batch_op.drop_column("access_token")


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("user_sessions") and "access_token" not in {
        column["name"] for column in inspector.get_columns("user_sessions")
    }:
        with op.batch_alter_table("user_sessions") as batch_op:
            batch_op.add_column(
                sa.Column(
                    "access_token",
                    sa.String(),
                    nullable=False,
                    server_default="",
                )
            )
        with op.batch_alter_table("user_sessions") as batch_op:
            batch_op.alter_column(
                "access_token",
                existing_type=sa.String(),
                existing_nullable=False,
                server_default=None,
            )
