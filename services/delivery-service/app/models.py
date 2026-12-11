import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Enum, Float
import enum

from .database import Base


class DeliveryStatus(str, enum.Enum):
    PENDING = "pending"
    DRIVER_ASSIGNED = "driver_assigned"
    PICKED_UP = "picked_up"
    DELIVERED = "delivered"
    FAILED = "failed"


class Delivery(Base):
    __tablename__ = "deliveries"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    order_id = Column(String, nullable=False, unique=True, index=True)
    customer_id = Column(String, nullable=False)
    driver_id = Column(String, nullable=True)       # null until assigned
    delivery_address = Column(String, nullable=False)
    status = Column(Enum(DeliveryStatus), default=DeliveryStatus.PENDING)
    estimated_minutes = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
