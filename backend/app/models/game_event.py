
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class GameEvent(Base):
    __tablename__ = "game_events"

    __table_args__ = (
        CheckConstraint(
            "event_type IN ('purchase', 'no_purchase', 'no_stock')",
            name="ck_game_events_type",
        ),
        CheckConstraint(
            "day_number >= 1",
            name="ck_game_events_day",
        ),
        CheckConstraint(
            "minute_of_day >= 0 AND minute_of_day < 1440",
            name="ck_game_events_minute",
        ),
        CheckConstraint(
            "quantity >= 0",
            name="ck_game_events_quantity",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    store_id: Mapped[int] = mapped_column(
        ForeignKey("stores.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    day_number: Mapped[int] = mapped_column(Integer, nullable=False)
    minute_of_day: Mapped[int] = mapped_column(Integer, nullable=False)

    customer_name: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
    )

    event_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    product_id: Mapped[int | None] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=True,
    )

    product_name: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    operation_id: Mapped[int | None] = mapped_column(
        ForeignKey("operations.id", ondelete="RESTRICT"),
        nullable=True,
    )

    message: Mapped[str] = mapped_column(
        String(250),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
