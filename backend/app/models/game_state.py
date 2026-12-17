
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class GameState(Base):
    __tablename__ = "game_states"

    __table_args__ = (
        UniqueConstraint("store_id", name="uq_game_states_store"),
        CheckConstraint(
            "day_number >= 1",
            name="ck_game_states_day_number",
        ),
        CheckConstraint(
            "minute_of_day >= 0 AND minute_of_day < 1440",
            name="ck_game_states_minute_of_day",
        ),
        CheckConstraint(
            "total_minutes >= 0",
            name="ck_game_states_total_minutes",
        ),
        CheckConstraint(
            "last_expense_day >= 0",
            name="ck_game_states_last_expense_day",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    store_id: Mapped[int] = mapped_column(
        ForeignKey("stores.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    day_number: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )

    minute_of_day: Mapped[int] = mapped_column(
        Integer,
        default=480,
        nullable=False,
    )

    total_minutes: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    last_expense_day: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
