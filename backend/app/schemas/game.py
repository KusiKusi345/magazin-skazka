
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class GameAdvanceRequest(BaseModel):
    minutes: int = Field(gt=0, le=10080)


class GameStateOut(BaseModel):
    id: int
    store_id: int
    day_number: int
    minute_of_day: int
    total_minutes: int
    current_time: str
    updated_at: datetime


class GameEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    day_number: int
    minute_of_day: int
    customer_name: str
    event_type: str
    product_id: int | None
    product_name: str | None
    quantity: int
    operation_id: int | None
    message: str
    created_at: datetime
