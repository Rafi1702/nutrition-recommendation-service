"""Rename user sessions table to account_session.

Revision ID: 607551f91e93
Revises: 2895a772d2c0
Create Date: 2026-10-29 17:03:17.462106

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '607551f91e93'
down_revision: Union[str, Sequence[str], None] = '2895a772d2c0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


SESSION_TABLE_NAMES = (
    "account_session",
    "user_sessions",
    "account_sessions",
    "_alembic_tmp_account_sessions",
)


def _session_table(bind) -> str | None:
    tables = set(sa.inspect(bind).get_table_names())
    return next((name for name in SESSION_TABLE_NAMES if name in tables), None)


def _drop_named_indexes(table_name: str) -> None:
    inspector = sa.inspect(op.get_bind())
    for index in inspector.get_indexes(table_name):
        if index["name"] in {
            "uq_user_sessions_user_id",
            "ix_user_sessions_id",
            "uq_account_sessions_account_id",
            "ix_account_sessions_id",
            "uq_account_session_account_id",
            "ix_account_session_id",
        }:
            op.drop_index(index["name"], table_name=table_name)


def upgrade() -> None:
    bind = op.get_bind()
    session_table = _session_table(bind)
    if session_table is None:
        raise RuntimeError(
            "No existing session table found to migrate to account_session"
        )

    tables = set(sa.inspect(bind).get_table_names())
    for stale_table in ("_alembic_tmp_account_sessions", "_alembic_tmp_account_session"):
        if stale_table in tables and stale_table != session_table:
            op.drop_table(stale_table)

    _drop_named_indexes(session_table)
    if session_table != "account_session":
        op.rename_table(session_table, "account_session")

    columns = {column["name"] for column in sa.inspect(bind).get_columns("account_session")}
    if "user_id" in columns and "account_id" not in columns:
        with op.batch_alter_table("account_session", recreate="always") as batch_op:
            batch_op.alter_column(
                "user_id",
                new_column_name="account_id",
                existing_type=sa.Integer(),
                existing_nullable=False,
            )
    elif "account_id" not in columns:
        raise RuntimeError(
            "Session table must contain either user_id or account_id"
        )

    indexes = {
        index["name"] for index in sa.inspect(bind).get_indexes("account_session")
    }
    if "ix_account_session_id" not in indexes:
        op.create_index("ix_account_session_id", "account_session", ["id"])
    if "uq_account_session_account_id" not in indexes:
        op.create_index(
            "uq_account_session_account_id",
            "account_session",
            ["account_id"],
            unique=True,
        )


def downgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if "account_session" not in tables:
        raise RuntimeError("account_session table does not exist")

    _drop_named_indexes("account_session")
    columns = {column["name"] for column in sa.inspect(bind).get_columns("account_session")}
    if "account_id" in columns and "user_id" not in columns:
        with op.batch_alter_table("account_session", recreate="always") as batch_op:
            batch_op.alter_column(
                "account_id",
                new_column_name="user_id",
                existing_type=sa.Integer(),
                existing_nullable=False,
            )
    op.rename_table("account_session", "user_sessions")
    indexes = {
        index["name"] for index in sa.inspect(bind).get_indexes("user_sessions")
    }
    if "ix_user_sessions_id" not in indexes:
        op.create_index("ix_user_sessions_id", "user_sessions", ["id"])
    if "uq_user_sessions_user_id" not in indexes:
        op.create_index(
            "uq_user_sessions_user_id",
            "user_sessions",
            ["user_id"],
            unique=True,
        )
