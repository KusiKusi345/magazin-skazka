"""add demand coefficients

Revision ID: f4c2e9d35b01
Revises: e3b1d8c24a90
Create Date: 2026-12-10
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f4c2e9d35b01"
down_revision: Union[str, Sequence[str], None] = "e3b1d8c24a90"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "demand_coefficients",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("store_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column(
            "coefficient",
            sa.Numeric(precision=6, scale=2),
            nullable=False,
        ),
        sa.Column("units_sold_period", sa.Integer(), nullable=False),
        sa.Column("sales_count_period", sa.Integer(), nullable=False),
        sa.Column("direction", sa.String(length=20), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("updated_game_day", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "coefficient >= 0.30 AND coefficient <= 2.00",
            name="ck_demand_coefficient_range",
        ),
        sa.ForeignKeyConstraint(
            ["store_id"],
            ["stores.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "store_id",
            "product_id",
            name="uq_demand_store_product",
        ),
    )
    op.create_index(
        op.f("ix_demand_coefficients_store_id"),
        "demand_coefficients",
        ["store_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_demand_coefficients_store_id"),
        table_name="demand_coefficients",
    )
    op.drop_table("demand_coefficients")
