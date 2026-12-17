from decimal import Decimal

from pydantic import BaseModel


class DemandItemOut(BaseModel):
    product_id: int
    product_name: str
    coefficient: Decimal
    direction: str
    explanation: str
    units_sold_period: int
    sales_count_period: int
    units_sold_total: int
    lookback_days: int
    current_stock: int
    min_coefficient: Decimal
    max_coefficient: Decimal


class DemandStateOut(BaseModel):
    store_id: int
    game_day: int
    note: str
    items: list[DemandItemOut]


class DemandResetOut(DemandStateOut):
    reset_count: int
