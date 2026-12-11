from datetime import datetime
from pydantic import BaseModel


class PaymentCreate(BaseModel):
    order_id: str
    customer_id: str
    amount: float
    payment_method: str = "mock_card"


class PaymentResponse(BaseModel):
    id: str
    order_id: str
    customer_id: str
    amount: float
    status: str
    payment_method: str
    created_at: datetime

    model_config = {"from_attributes": True}
