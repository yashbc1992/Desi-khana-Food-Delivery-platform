import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Text

from .database import Base


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    order_id = Column(String, nullable=False, index=True)
    customer_id = Column(String, nullable=False)
    channel = Column(String, nullable=False)   # "sms" | "email" | "push"
    event_type = Column(String, nullable=False) # "order_created" | "payment_completed" etc.
    message = Column(Text, nullable=False)
    sent_at = Column(DateTime, default=datetime.utcnow)
