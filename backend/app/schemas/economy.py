
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class StoreCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    initial_capital: Decimal = Field(gt=0)


class StoreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    stage: str
    cash_balance: Decimal
    reputation: int
    is_active: bool


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    category: str = Field(default="Продукты", max_length=100)
    purchase_price: Decimal = Field(gt=0)
    selling_price: Decimal = Field(gt=0)


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str
    purchase_price: Decimal
    selling_price: Decimal
    is_active: bool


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
    items: list[OperationItemOut] = []


class InventoryOut(BaseModel):
    id: int
    product_id: int
    product_name: str
    category: str
    quantity: int
    average_cost: Decimal
    selling_price: Decimal
