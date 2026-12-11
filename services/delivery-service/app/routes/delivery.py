import json
import logging
import os
import uuid
from datetime import datetime

import redis as redis_client
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Delivery, DeliveryStatus

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/delivery", tags=["delivery"])

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")


def get_redis():
    return redis_client.Redis.from_url(REDIS_URL)


# ── Schemas ──────────────────────────────────────────────────────────────────

class DeliveryResponse(BaseModel):
    id: str
    order_id: str
    customer_id: str
    driver_id: str | None
    delivery_address: str
    status: str
    estimated_minutes: float | None
    created_at: datetime

    model_config = {"from_attributes": True}


class LocationUpdate(BaseModel):
    latitude: float
    longitude: float


class LocationResponse(BaseModel):
    driver_id: str
    latitude: float
    longitude: float
    updated_at: str


# ── Routes ───────────────────────────────────────────────────────────────────

@router.get("/{order_id}", response_model=DeliveryResponse)
def get_delivery_status(order_id: str, db: Session = Depends(get_db)):
    delivery = db.query(Delivery).filter(Delivery.order_id == order_id).first()
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found for this order")
    return delivery


@router.post("/{order_id}/assign", response_model=DeliveryResponse)
def assign_driver(order_id: str, db: Session = Depends(get_db)):
    """
    Manually assign a driver to an order.
    In production: matches nearest available driver.
    Locally: assigns a mock driver.
    """
    delivery = db.query(Delivery).filter(Delivery.order_id == order_id).first()
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found")
    if delivery.driver_id:
        raise HTTPException(status_code=400, detail="Driver already assigned")

    mock_driver_id = f"driver_{str(uuid.uuid4())[:8]}"
    delivery.driver_id = mock_driver_id
    delivery.status = DeliveryStatus.DRIVER_ASSIGNED
    delivery.estimated_minutes = 30.0
    db.commit()
    db.refresh(delivery)

    # Publish event so notification-service sends SMS
    r = get_redis()
    r.publish("events:driver_assigned", json.dumps({
        "event": "driver_assigned",
        "order_id": order_id,
        "customer_id": delivery.customer_id,
        "driver_id": mock_driver_id,
        "estimated_minutes": 30,
    }))

    return delivery


@router.post("/location/{driver_id}")
def update_driver_location(driver_id: str, payload: LocationUpdate):
    """
    Driver app calls this every 10s to update their GPS position.
    Stored in Redis (not Postgres) — ephemeral, fast, no history needed.

    Key: driver:location:{driver_id}
    Value: JSON {lat, lng, updated_at}
    TTL: 60s (driver is considered offline if no update for 60s)
    """
    r = get_redis()
    location = {
        "driver_id": driver_id,
        "latitude": payload.latitude,
        "longitude": payload.longitude,
        "updated_at": datetime.utcnow().isoformat(),
    }
    r.setex(
        f"driver:location:{driver_id}",
        60,  # TTL: 60 seconds
        json.dumps(location),
    )
    return {"message": "Location updated", "driver_id": driver_id}


@router.get("/location/{driver_id}", response_model=LocationResponse)
def get_driver_location(driver_id: str):
    """
    Customer app polls this to show driver on map.
    Data comes from Redis, not DB.
    """
    r = get_redis()
    raw = r.get(f"driver:location:{driver_id}")
    if not raw:
        raise HTTPException(
            status_code=404,
            detail="Driver location not found (driver may be offline)"
        )
    return json.loads(raw)
