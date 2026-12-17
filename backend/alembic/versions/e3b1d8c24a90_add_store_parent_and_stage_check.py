"""add store parent_store_id and stage check

Revision ID: e3b1d8c24a90
Revises: d2a9c4e17f30
Create Date: 2026-12-10
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e3b1d8c24a90"
down_revision: Union[str, Sequence[str], None] = "d2a9c4e17f30"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "stores",
        sa.Column("parent_store_id", sa.Integer(), nullable=True),
    )
    op.create_index(
        op.f("ix_stores_parent_store_id"),
        "stores",
        ["parent_store_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_stores_parent_store_id",
        "stores",
        "stores",
        ["parent_store_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_stores_stage",
        "stores",
        "stage IN ('kiosk', 'store', 'chain')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_stores_stage", "stores", type_="check")
    op.drop_constraint("fk_stores_parent_store_id", "stores", type_="foreignkey")
    op.drop_index(op.f("ix_stores_parent_store_id"), table_name="stores")
    op.drop_column("stores", "parent_store_id")
