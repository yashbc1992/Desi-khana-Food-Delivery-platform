import json
import logging
from typing import List

import redis as redis_client
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Order, OrderItem, OrderStatus
from ..schemas import OrderCreate, OrderResponse, StatusUpdate

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/orders", tags=["orders"])


def get_redis():
    import os
    r = redis_client.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379"))
    return r


@router.post("/", response_model=OrderResponse, status_code=201)
def create_order(payload: OrderCreate, db: Session = Depends(get_db)):
    """
    Create a new order.
    After saving to DB, publishes an event to Redis channel 'events:order_created'
    so payment-service and notification-service can react.
    """
    # Calculate total
    total = sum(item.unit_price * item.quantity for item in payload.items)

    # Save order to DB
    order = Order(
        customer_id=payload.customer_id,
        restaurant_id=payload.restaurant_id,
        delivery_address=payload.delivery_address,
        total_amount=total,
        status=OrderStatus.PENDING,
    )
    db.add(order)
    db.flush()  # get the generated ID before committing

    for item_data in payload.items:
        item = OrderItem(
            order_id=order.id,
            item_name=item_data.item_name,
            quantity=item_data.quantity,
            unit_price=item_data.unit_price,
        )
        db.add(item)

    db.commit()
    db.refresh(order)

    # Publish event to Redis (replaces SQS in production)
    try:
        r = get_redis()
        event = {
            "event": "order_created",
            "order_id": order.id,
            "customer_id": order.customer_id,
            "restaurant_id": order.restaurant_id,
            "total_amount": order.total_amount,
            "delivery_address": order.delivery_address,
        }
        r.publish("events:order_created", json.dumps(event))
        logger.info(f"Published order_created event for order {order.id}")
    except Exception as e:
        # Don't fail the request if Redis publish fails
        logger.error(f"Failed to publish order event: {e}")

    return order


@router.get("/{order_id}", response_model=OrderResponse)
def get_order(order_id: str, db: Session = Depends(get_db)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


@router.get("/", response_model=List[OrderResponse])
def list_orders(customer_id: str = None, db: Session = Depends(get_db)):
    query = db.query(Order)
    if customer_id:
        query = query.filter(Order.customer_id == customer_id)
    return query.order_by(Order.created_at.desc()).all()


@router.patch("/{order_id}/status", response_model=OrderResponse)
def update_order_status(order_id: str, payload: StatusUpdate, db: Session = Depends(get_db)):
    """Internal endpoint — called by other services to update order status."""
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    try:
        order.status = OrderStatus(payload.status)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid status: {payload.status}")

    db.commit()
    db.refresh(order)
    return order
