
from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class FinanceSummary(BaseModel):
    store_id: int
    date_from: date | None
    date_to: date | None

    initial_capital: Decimal
    purchases_total: Decimal
    revenue: Decimal
    cost_of_goods: Decimal
    gross_profit: Decimal
    expenses: Decimal
    net_profit: Decimal
    owner_withdrawals: Decimal

    cash_balance: Decimal
    operations_count: int
