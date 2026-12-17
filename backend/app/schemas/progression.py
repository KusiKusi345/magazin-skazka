from decimal import Decimal

from pydantic import BaseModel


class ProgressionRequirement(BaseModel):
    key: str
    label: str
    required: Decimal | int
    current: Decimal | int
    met: bool


class NetworkStoreOut(BaseModel):
    id: int
    name: str
    stage: str
    cash_balance: Decimal
    is_headquarters: bool


class ProgressionOut(BaseModel):
    store_id: int
    stage: str
    stage_label: str
    next_stage: str | None
    next_stage_label: str | None
    upgrade_cost: Decimal | None
    upgrade_title: str | None
    can_upgrade: bool
    blockers: list[str]
    requirements: list[ProgressionRequirement]
    capabilities: list[str]
    assortment_limit: int
    automation_limit: int
    network_stores: list[NetworkStoreOut]


class NetworkBranchFinanceOut(BaseModel):
    store_id: int
    name: str
    stage: str
    cash_balance: Decimal
    revenue: Decimal
    expenses: Decimal
    net_profit: Decimal
    sales_count: int
    sku_count: int


class NetworkFinanceOut(BaseModel):
    headquarters_id: int
    store_ids: list[int]
    cash_balance: Decimal
    revenue: Decimal
    expenses: Decimal
    net_profit: Decimal
    sales_count: int
    operations_count: int
    branches: list[NetworkBranchFinanceOut]
