"""add per-store purchase and selling prices on inventory

Revision ID: c6e4a1b57d23
Revises: f4c2e9d35b01
Create Date: 2026-12-10
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c6e4a1b57d23"
down_revision: Union[str, Sequence[str], None] = "f4c2e9d35b01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "inventory",
        sa.Column("purchase_price", sa.Numeric(precision=12, scale=2), nullable=True),
    )
    op.add_column(
        "inventory",
        sa.Column("selling_price", sa.Numeric(precision=12, scale=2), nullable=True),
    )
    op.execute(
        sa.text(
            """
            UPDATE inventory AS inv
            SET
                purchase_price = products.purchase_price,
                selling_price = products.selling_price
            FROM products
            WHERE products.id = inv.product_id
            """
        )
    )
    op.alter_column(
        "inventory",
        "purchase_price",
        existing_type=sa.Numeric(precision=12, scale=2),
        nullable=False,
    )
    op.alter_column(
        "inventory",
        "selling_price",
        existing_type=sa.Numeric(precision=12, scale=2),
        nullable=False,
    )
    op.create_check_constraint(
        "ck_inventory_purchase_price",
        "inventory",
        "purchase_price > 0",
    )
    op.create_check_constraint(
        "ck_inventory_selling_price",
        "inventory",
        "selling_price > 0",
    )


def downgrade() -> None:
    op.drop_constraint("ck_inventory_selling_price", "inventory", type_="check")
    op.drop_constraint("ck_inventory_purchase_price", "inventory", type_="check")
    op.drop_column("inventory", "selling_price")
    op.drop_column("inventory", "purchase_price")
