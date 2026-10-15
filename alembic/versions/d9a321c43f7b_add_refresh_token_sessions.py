"""Store refresh token fingerprints for revocation.

Revision ID: d9a321c43f7b
Revises: b138d87a45f2
Create Date: 2026-10-15

"""
import hashlib
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d9a321c43f7b"
down_revision: Union[str, Sequence[str], None] = "b138d87a45f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("user_sessions"):
        rows = []
    else:
        legacy = sa.Table(
            "user_sessions",
            sa.MetaData(),
            autoload_with=bind,
        )
        token_column = (
            "refresh_token_hash"
            if "refresh_token_hash" in legacy.c
            else "refresh_token"
        )
        if token_column not in legacy.c:
            raise RuntimeError("user_sessions has no refresh token column to migrate")
        rows = bind.execute(
            sa.select(
                legacy.c.id,
                legacy.c.user_id,
                legacy.c[token_column],
                legacy.c.created_at,
                legacy.c.expires_at,
            )
        ).mappings().all()

    op.drop_table("user_sessions", if_exists=True)
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("refresh_token_hash", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["account.id"]),
        sa.UniqueConstraint(
            "refresh_token_hash",
            name="uq_user_sessions_refresh_token_hash",
        ),
    )
    op.create_index("ix_user_sessions_id", "user_sessions", ["id"])

    migrated_rows = []
    seen_token_hashes = set()
    for row in rows:
        existing_value = row[token_column]
        token_hash = (
            existing_value
            if token_column == "refresh_token_hash"
            else hashlib.sha256(existing_value.encode("utf-8")).hexdigest()
        )
        if token_hash in seen_token_hashes:
            continue
        seen_token_hashes.add(token_hash)
        migrated_rows.append(
            {
                "id": row["id"],
                "user_id": row["user_id"],
                "refresh_token_hash": token_hash,
                "created_at": row["created_at"],
                "expires_at": row["expires_at"],
            }
        )
    if migrated_rows:
        bind.execute(
            sa.text(
                "INSERT INTO user_sessions "
                "(id, user_id, refresh_token_hash, created_at, expires_at) "
                "VALUES (:id, :user_id, :refresh_token_hash, :created_at, :expires_at)"
            ),
            migrated_rows,
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("user_sessions"):
        op.drop_table("user_sessions")