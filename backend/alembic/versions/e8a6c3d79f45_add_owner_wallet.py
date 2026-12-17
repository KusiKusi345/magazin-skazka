"""add shared owner wallet and deposit operation type

Revision ID: e8a6c3d79f45
Revises: d7f5b2c68e34
Create Date: 2026-12-10
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e8a6c3d79f45"
down_revision: Union[str, Sequence[str], None] = "d7f5b2c68e34"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "owner_wallet",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "cash_balance",
            sa.Numeric(precision=14, scale=2),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "cash_balance >= 0",
            name="ck_owner_wallet_cash_balance",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    # Начальный баланс = уже записанные изъятия. Новых операций не создаём.
    op.execute(
        sa.text(
            """
            INSERT INTO owner_wallet (id, cash_balance, updated_at)
            SELECT
                1,
                COALESCE(SUM(owner_cash_delta), 0),
                NOW()
            FROM operations
            """
        )
    )

    op.drop_constraint("ck_operation_type", "operations", type_="check")
    op.create_check_constraint(
        "ck_operation_type",
        "operations",
        "operation_type IN ("
        "'initial_capital', 'purchase', 'sale', "
        "'withdrawal', 'owner_deposit', 'expense')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_operation_type", "operations", type_="check")
    op.create_check_constraint(
        "ck_operation_type",
        "operations",
        "operation_type IN ("
        "'initial_capital', 'purchase', 'sale', 'withdrawal', 'expense')",
    )
    op.drop_table("owner_wallet")
