from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, Field


class OrderItemCreate(BaseModel):
    item_name: str
    quantity: int = Field(gt=0)
    unit_price: float = Field(gt=0)


class OrderCreate(BaseModel):
    customer_id: str
    restaurant_id: str
    delivery_address: str
    items: List[OrderItemCreate]


class OrderItemResponse(BaseModel):
    id: str
    item_name: str
    quantity: int
    unit_price: float

    model_config = {"from_attributes": True}


class OrderResponse(BaseModel):
    id: str
    customer_id: str
    restaurant_id: str
    status: str
    total_amount: float
    delivery_address: str
    created_at: datetime
    items: List[OrderItemResponse]

    model_config = {"from_attributes": True}


class StatusUpdate(BaseModel):
    status: str
