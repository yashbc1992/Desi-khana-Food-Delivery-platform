from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Notification

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationResponse:
    pass


from pydantic import BaseModel
from datetime import datetime


class NotificationOut(BaseModel):
    id: str
    order_id: str
    customer_id: str
    channel: str
    event_type: str
    message: str
    sent_at: datetime

    model_config = {"from_attributes": True}


@router.get("/order/{order_id}", response_model=List[NotificationOut])
def get_notifications_for_order(order_id: str, db: Session = Depends(get_db)):
    """Check all notifications sent for an order — useful for debugging the event flow."""
    return db.query(Notification).filter(
        Notification.order_id == order_id
    ).order_by(Notification.sent_at).all()


@router.get("/customer/{customer_id}", response_model=List[NotificationOut])
def get_notifications_for_customer(customer_id: str, db: Session = Depends(get_db)):
    return db.query(Notification).filter(
        Notification.customer_id == customer_id
    ).order_by(Notification.sent_at.desc()).limit(50).all()
