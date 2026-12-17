from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AutomationRule(Base):
    __tablename__ = "automation_rules"

    __table_args__ = (
        UniqueConstraint(
            "store_id",
            "product_id",
            name="uq_automation_rule_store_product",
        ),
        CheckConstraint(
            "min_quantity >= 0",
            name="ck_automation_min_quantity",
        ),
        CheckConstraint(
            "reorder_quantity > 0",
            name="ck_automation_reorder_quantity",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    store_id: Mapped[int] = mapped_column(
        ForeignKey("stores.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )

    min_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    reorder_quantity: Mapped[int] = mapped_column(Integer, nullable=False)

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class AutomationEvent(Base):
    __tablename__ = "automation_events"

    __table_args__ = (
        CheckConstraint(
            "event_type IN ('purchase_completed', 'insufficient_funds')",
            name="ck_automation_event_type",
        ),
        CheckConstraint(
            "game_day >= 1",
            name="ck_automation_event_game_day",
        ),
        CheckConstraint(
            "stock_before >= 0",
            name="ck_automation_event_stock_before",
        ),
        CheckConstraint(
            "reorder_quantity > 0",
            name="ck_automation_event_reorder_quantity",
        ),
        Index(
            "uq_automation_insufficient_rule_day",
            "rule_id",
            "game_day",
            unique=True,
            postgresql_where=text(
                "event_type = 'insufficient_funds' AND rule_id IS NOT NULL"
            ),
        ),
        Index(
            "uq_automation_purchase_rule_day",
            "rule_id",
            "game_day",
            unique=True,
            postgresql_where=text(
                "event_type = 'purchase_completed' AND rule_id IS NOT NULL"
            ),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    store_id: Mapped[int] = mapped_column(
        ForeignKey("stores.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    rule_id: Mapped[int | None] = mapped_column(
        ForeignKey("automation_rules.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )

    game_day: Mapped[int] = mapped_column(Integer, nullable=False)

    event_type: Mapped[str] = mapped_column(String(30), nullable=False)

    stock_before: Mapped[int] = mapped_column(Integer, nullable=False)
    reorder_quantity: Mapped[int] = mapped_column(Integer, nullable=False)

    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    total_cost: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )

    available_cash: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )

    operation_id: Mapped[int | None] = mapped_column(
        ForeignKey("operations.id", ondelete="RESTRICT"),
        nullable=True,
    )

    message: Mapped[str] = mapped_column(Text, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )
