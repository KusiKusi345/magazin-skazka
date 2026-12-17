"""add last expense day

Revision ID: c1d8e4a90b12
Revises: a4b7c9d2e601
Create Date: 2026-12-09
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c1d8e4a90b12"
down_revision: Union[str, Sequence[str], None] = "a4b7c9d2e601"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "game_states",
        sa.Column(
            "last_expense_day",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
    )

    op.execute(
        sa.text(
            "UPDATE game_states SET last_expense_day = day_number"
        )
    )

    op.create_check_constraint(
        "ck_game_states_last_expense_day",
        "game_states",
        "last_expense_day >= 0",
    )

    op.alter_column(
        "game_states",
        "last_expense_day",
        server_default=None,
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_game_states_last_expense_day",
        "game_states",
        type_="check",
    )
    op.drop_column("game_states", "last_expense_day")
