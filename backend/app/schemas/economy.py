
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class StoreCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    initial_capital: Decimal = Field(gt=0)
    parent_store_id: int | None = None


class StoreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    stage: str
    cash_balance: Decimal
    reputation: int
    is_active: bool
    parent_store_id: int | None = None


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    category: str = Field(default="Продукты", max_length=100)
    description: str = Field(default="", max_length=2000)
    purchase_price: Decimal = Field(gt=0)
    selling_price: Decimal = Field(gt=0)


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str
    description: str = ""
    purchase_price: Decimal
    selling_price: Decimal
    is_active: bool
    quantity: int | None = None
    average_cost: Decimal | None = None
    stock_value: Decimal | None = None


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    purchase_price: Decimal | None = Field(default=None, gt=0)
    selling_price: Decimal | None = Field(default=None, gt=0)


class TransactionRequest(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0)


class WithdrawalRequest(BaseModel):
    amount: Decimal = Field(gt=0)


class OperationItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    product_name: str
    quantity: int
    stock_delta: int
    unit_price: Decimal
    unit_cost: Decimal
    line_total: Decimal


class OperationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    operation_type: str
    cash_delta: Decimal
    owner_cash_delta: Decimal
    revenue: Decimal
    cost_of_goods: Decimal
    expense: Decimal
    profit: Decimal
    description: str | None
    created_at: datetime
    items: list[OperationItemOut] = []


class InventoryOut(BaseModel):
    id: int
    product_id: int
    product_name: str
    category: str
    quantity: int
    average_cost: Decimal
    purchase_price: Decimal
    selling_price: Decimal
    stock_value: Decimal
