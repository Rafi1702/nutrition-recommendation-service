"""alter_age_column_to_be_birth

Revision ID: 26a25698fe26
Revises: bc81a43d90ef
Create Date: 2026-10-23 12:40:14.339458

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '26a25698fe26'
down_revision: Union[str, Sequence[str], None] = 'bc81a43d90ef'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
      'user_profile', sa.Column('birth', sa.DateTime(), nullable=True)
    )

  # 2. Update existing rows with a default date
    op.execute("UPDATE user_profile SET birth = '2002-01-01' WHERE birth IS NULL")

  # 3. Alter the column to NOT NULL using batch_alter_table (required for SQLite)
    with op.batch_alter_table('user_profile', schema=None) as batch_op:
        batch_op.alter_column(
            'birth', existing_type=sa.DateTime(), nullable=False
        )

    # 4. Drop the old 'age' column
    op.drop_column('user_profile', 'age')


def downgrade() -> None:
  """Downgrade schema."""
  # 1. Add column as nullable first so SQLite doesn't complain
  op.add_column('user_profile', sa.Column('age', sa.INTEGER(), nullable=True))

  # 2. Run your custom update query
  op.execute("UPDATE user_profile SET age = 25 WHERE birth IS NULL")

  # (Optional safety check: make sure NO rows are left with NULL age before locking it down)
  op.execute("UPDATE user_profile SET age = 25 WHERE age IS NULL")

  # 3. Alter the column to NOT NULL using batch_alter_table (required for SQLite)
  with op.batch_alter_table('user_profile', schema=None) as batch_op:
    batch_op.alter_column(
        'age', existing_type=sa.INTEGER(), nullable=False
    )

  # 4. Drop the birth column
  op.drop_column('user_profile', 'birth')
