"""add automation rules and events

Revision ID: d2a9c4e17f30
Revises: c1d8e4a90b12
Create Date: 2026-12-10
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d2a9c4e17f30"
down_revision: Union[str, Sequence[str], None] = "c1d8e4a90b12"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "automation_rules",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("store_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("min_quantity", sa.Integer(), nullable=False),
        sa.Column("reorder_quantity", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "min_quantity >= 0",
            name="ck_automation_min_quantity",
        ),
        sa.CheckConstraint(
            "reorder_quantity > 0",
            name="ck_automation_reorder_quantity",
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
            name="uq_automation_rule_store_product",
        ),
    )
    op.create_index(
        op.f("ix_automation_rules_store_id"),
        "automation_rules",
        ["store_id"],
        unique=False,
    )

    op.create_table(
        "automation_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("store_id", sa.Integer(), nullable=False),
        sa.Column("rule_id", sa.Integer(), nullable=True),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("game_day", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=30), nullable=False),
        sa.Column("stock_before", sa.Integer(), nullable=False),
        sa.Column("reorder_quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("total_cost", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("available_cash", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("operation_id", sa.Integer(), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "event_type IN ('purchase_completed', 'insufficient_funds')",
            name="ck_automation_event_type",
        ),
        sa.CheckConstraint(
            "game_day >= 1",
            name="ck_automation_event_game_day",
        ),
        sa.CheckConstraint(
            "stock_before >= 0",
            name="ck_automation_event_stock_before",
        ),
        sa.CheckConstraint(
            "reorder_quantity > 0",
            name="ck_automation_event_reorder_quantity",
        ),
        sa.ForeignKeyConstraint(
            ["store_id"],
            ["stores.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["rule_id"],
            ["automation_rules.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["operation_id"],
            ["operations.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_automation_events_store_id"),
        "automation_events",
        ["store_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_automation_events_rule_id"),
        "automation_events",
        ["rule_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_automation_events_created_at"),
        "automation_events",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "uq_automation_insufficient_rule_day",
        "automation_events",
        ["rule_id", "game_day"],
        unique=True,
        postgresql_where=sa.text(
            "event_type = 'insufficient_funds' AND rule_id IS NOT NULL"
        ),
    )
    op.create_index(
        "uq_automation_purchase_rule_day",
        "automation_events",
        ["rule_id", "game_day"],
        unique=True,
        postgresql_where=sa.text(
            "event_type = 'purchase_completed' AND rule_id IS NOT NULL"
        ),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_automation_purchase_rule_day",
        table_name="automation_events",
    )
    op.drop_index(
        "uq_automation_insufficient_rule_day",
        table_name="automation_events",
    )
    op.drop_index(
        op.f("ix_automation_events_created_at"),
        table_name="automation_events",
    )
    op.drop_index(
        op.f("ix_automation_events_rule_id"),
        table_name="automation_events",
    )
    op.drop_index(
        op.f("ix_automation_events_store_id"),
        table_name="automation_events",
    )
    op.drop_table("automation_events")
    op.drop_index(
        op.f("ix_automation_rules_store_id"),
        table_name="automation_rules",
    )
    op.drop_table("automation_rules")
