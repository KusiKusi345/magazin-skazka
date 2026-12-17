from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, Integer, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class OwnerWallet(Base):
    __tablename__ = "owner_wallet"

    __table_args__ = (
        CheckConstraint(
            "cash_balance >= 0",
            name="ck_owner_wallet_cash_balance",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    cash_balance: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        default=Decimal("0.00"),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
