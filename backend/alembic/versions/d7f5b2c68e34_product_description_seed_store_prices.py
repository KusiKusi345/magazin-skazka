"""add product description and seed missing store inventory prices

Revision ID: d7f5b2c68e34
Revises: c6e4a1b57d23
Create Date: 2026-12-10
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d7f5b2c68e34"
down_revision: Union[str, Sequence[str], None] = "c6e4a1b57d23"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column(
            "description",
            sa.Text(),
            server_default="",
            nullable=False,
        ),
    )
    op.alter_column(
        "products",
        "description",
        server_default=None,
        existing_type=sa.Text(),
    )

    # Для точек, где товар уже участвовал в операциях, но строки склада нет:
    # создаём Inventory с нулевым остатком и ценами из каталога.
    # Существующие строки не дублируются. Операции не меняются.
    op.execute(
        sa.text(
            """
            INSERT INTO inventory (
                store_id,
                product_id,
                quantity,
                average_cost,
                purchase_price,
                selling_price
            )
            SELECT DISTINCT
                operations.store_id,
                operation_items.product_id,
                0,
                0,
                products.purchase_price,
                products.selling_price
            FROM operation_items
            JOIN operations
                ON operations.id = operation_items.operation_id
            JOIN products
                ON products.id = operation_items.product_id
            WHERE NOT EXISTS (
                SELECT 1
                FROM inventory
                WHERE inventory.store_id = operations.store_id
                  AND inventory.product_id = operation_items.product_id
            )
            """
        )
    )


def downgrade() -> None:
    op.drop_column("products", "description")
