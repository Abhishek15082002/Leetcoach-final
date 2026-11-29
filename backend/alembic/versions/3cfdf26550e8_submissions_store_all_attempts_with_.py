"""submissions: store all attempts with leetcode id

Revision ID: 3cfdf26550e8
Revises: 3bcabc3b9247
Create Date: 2026-11-29 12:36:18.296149
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '3cfdf26550e8'
down_revision: str | None = '3bcabc3b9247'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Postgres named the old unique constraint itself; SQLite left it unnamed. For SQLite we
# give unnamed constraints a predictable name during the batch rebuild, so we can drop it.
OLD_PG_NAME = "submissions_profile_id_problem_id_submitted_at_key"
SQLITE_NAMING = {"uq": "uq_%(table_name)s_%(column_0_name)s"}
OLD_SQLITE_NAME = "uq_submissions_profile_id"


def _old_constraint_name() -> str:
    return OLD_PG_NAME if op.get_context().dialect.name == "postgresql" else OLD_SQLITE_NAME


def upgrade() -> None:
    with op.batch_alter_table("submissions", naming_convention=SQLITE_NAMING) as batch_op:
        batch_op.add_column(sa.Column("external_id", sa.String(length=30), nullable=False))
        batch_op.drop_constraint(_old_constraint_name(), type_="unique")
        batch_op.create_unique_constraint(
            "uq_submissions_profile_external", ["profile_id", "external_id"]
        )


def downgrade() -> None:
    with op.batch_alter_table("submissions") as batch_op:
        batch_op.drop_constraint("uq_submissions_profile_external", type_="unique")
        batch_op.create_unique_constraint(
            _old_constraint_name(), ["profile_id", "problem_id", "submitted_at"]
        )
        batch_op.drop_column("external_id")
