from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class DemandCoefficient(Base):
    __tablename__ = "demand_coefficients"

    __table_args__ = (
        UniqueConstraint(
            "store_id",
            "product_id",
            name="uq_demand_store_product",
        ),
        CheckConstraint(
            "coefficient >= 0.30 AND coefficient <= 2.00",
            name="ck_demand_coefficient_range",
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

    coefficient: Mapped[Decimal] = mapped_column(
        Numeric(6, 2),
        default=Decimal("1.00"),
        nullable=False,
    )

    units_sold_period: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    sales_count_period: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    direction: Mapped[str] = mapped_column(
        String(20),
        default="stable",
        nullable=False,
    )

    explanation: Mapped[str] = mapped_column(
        Text,
        default="Коэффициент ещё не обновлялся.",
        nullable=False,
    )

    updated_game_day: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
