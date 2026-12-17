
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class FinanceSummary(BaseModel):
    store_id: int
    date_from: date | None
    date_to: date | None
    period_kind: str
    period_label: str

    initial_capital: Decimal
    purchases_total: Decimal
    revenue: Decimal
    cost_of_goods: Decimal
    gross_profit: Decimal
    expenses: Decimal
    net_profit: Decimal
    owner_withdrawals: Decimal
    owner_deposits: Decimal

    cash_balance: Decimal
    operations_count: int


class CashReconciliation(BaseModel):
    store_id: int
    current_cash: Decimal
    initial_capital: Decimal
    operations_cash_delta: Decimal
    all_operations_cash_delta: Decimal
    calculated_cash: Decimal
    difference: Decimal
    is_balanced: bool
    status_label: str
    operations_count: int
    formula: str


class OwnerWalletOut(BaseModel):
    cash_balance: Decimal
    operations_owner_cash_delta: Decimal
    is_balanced: bool
    status_label: str
    updated_at: datetime | None
    formula: str


class OwnerTransferOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    store_name: str
    operation_type: str
    cash_delta: Decimal
    owner_cash_delta: Decimal
    revenue: Decimal
    expense: Decimal
    profit: Decimal
    description: str | None
    created_at: datetime
