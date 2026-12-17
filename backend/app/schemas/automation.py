from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class AutomationRuleCreate(BaseModel):
    product_id: int = Field(gt=0)
    min_quantity: int = Field(ge=0)
    reorder_quantity: int = Field(gt=0)
    is_active: bool = True


class AutomationRuleUpdate(BaseModel):
    min_quantity: int | None = Field(default=None, ge=0)
    reorder_quantity: int | None = Field(default=None, gt=0)
    is_active: bool | None = None


class AutomationRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    product_id: int
    product_name: str
    purchase_price: Decimal
    current_quantity: int
    min_quantity: int
    reorder_quantity: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AutomationEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    rule_id: int | None
    product_id: int
    product_name: str
    game_day: int
    event_type: str
    stock_before: int
    reorder_quantity: int
    unit_price: Decimal
    total_cost: Decimal
    available_cash: Decimal
    operation_id: int | None
    message: str
    created_at: datetime
