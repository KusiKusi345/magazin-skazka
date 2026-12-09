
"""add store reputation

Revision ID: a4b7c9d2e601
Revises: 79f2eb234018
Create Date: 2026-12-09
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a4b7c9d2e601"
down_revision: Union[str, Sequence[str], None] = "79f2eb234018"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "stores",
        sa.Column(
            "reputation",
            sa.Integer(),
            server_default="50",
            nullable=False,
        ),
    )

    op.create_check_constraint(
        "ck_stores_reputation",
        "stores",
        "reputation >= 0 AND reputation <= 100",
    )

    op.alter_column(
        "stores",
        "reputation",
        server_default=None,
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_stores_reputation",
        "stores",
        type_="check",
    )

    op.drop_column("stores", "reputation")
