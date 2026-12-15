"""profiles: full_synced_at; credentials: no length limit on encrypted cookies

Revision ID: a41c7d92be10
Revises: e3f535cbc478
Create Date: 2026-12-15 19:10:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = 'a41c7d92be10'
down_revision: str | None = 'e3f535cbc478'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('profiles', schema=None) as batch_op:
        batch_op.add_column(sa.Column('full_synced_at', sa.DateTime(timezone=True), nullable=True))
    with op.batch_alter_table('leetcode_credentials', schema=None) as batch_op:
        batch_op.alter_column('session_encrypted', existing_type=sa.String(2000), type_=sa.Text(), existing_nullable=False)
        batch_op.alter_column('csrf_encrypted', existing_type=sa.String(500), type_=sa.Text(), existing_nullable=False)


def downgrade() -> None:
    with op.batch_alter_table('leetcode_credentials', schema=None) as batch_op:
        batch_op.alter_column('csrf_encrypted', existing_type=sa.Text(), type_=sa.String(500), existing_nullable=False)
        batch_op.alter_column('session_encrypted', existing_type=sa.Text(), type_=sa.String(2000), existing_nullable=False)
    with op.batch_alter_table('profiles', schema=None) as batch_op:
        batch_op.drop_column('full_synced_at')
