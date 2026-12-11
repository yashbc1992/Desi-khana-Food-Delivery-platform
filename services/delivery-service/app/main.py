"""
Delivery Service
================
Responsibilities:
  1. Track delivery status (PENDING → DRIVER_ASSIGNED → PICKED_UP → DELIVERED)
  2. Store driver real-time location in Redis (60s TTL — ephemeral)
  3. Subscribe to 'events:payment_completed' → create delivery record

Design note on Redis for location:
  Driver sends GPS every 10s → Redis key with 60s TTL
  Much better than writing to Postgres every 10s for 100 drivers
  This is a common pattern (Uber, Swiggy, Zomato all do this)
"""
import json
import logging
import os
import threading

import redis
from dotenv import load_dotenv
from fastapi import FastAPI

from .database import engine, Base, SessionLocal
from .models import Delivery, DeliveryStatus
from .routes.delivery import router as delivery_router

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Desi Khana — Delivery Service",
    description="Manages delivery tracking. Driver location stored in Redis.",
    version="1.0.0",
)

app.include_router(delivery_router)

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")


def handle_payment_completed(event_data: dict):
    """
    When payment is confirmed, create a delivery record (status=PENDING).
    Driver assignment happens later via POST /delivery/{order_id}/assign.
    """
    order_id = event_data.get("order_id")
    customer_id = event_data.get("customer_id")
    delivery_address = event_data.get("delivery_address", "Unknown address")

    logger.info(f"[EVENT] payment_completed — creating delivery for order {order_id}")

    db = SessionLocal()
    try:
        # Idempotency
        existing = db.query(Delivery).filter(Delivery.order_id == order_id).first()
        if existing:
            return

        delivery = Delivery(
            order_id=order_id,
            customer_id=customer_id,
            delivery_address=delivery_address,
            status=DeliveryStatus.PENDING,
        )
        db.add(delivery)
        db.commit()
        logger.info(f"Delivery record created for order {order_id}")
    except Exception as e:
        logger.error(f"Error creating delivery record: {e}")
        db.rollback()
    finally:
        db.close()


def redis_subscriber():
    """Retries until Redis is available, then listens indefinitely."""
    import time
    while True:
        try:
            logger.info("Connecting to Redis...")
            r = redis.Redis.from_url(REDIS_URL)
            r.ping()
            pubsub = r.pubsub()
            pubsub.subscribe("events:payment_completed")
            logger.info("Subscribed to: events:payment_completed")

            for message in pubsub.listen():
                if message["type"] != "message":
                    continue
                try:
                    data = json.loads(message["data"])
                    if data.get("event") == "payment_completed":
                        handle_payment_completed(data)
                except Exception as e:
                    logger.error(f"Error handling message: {e}")
        except Exception as e:
            logger.error(f"Redis subscriber error: {e}. Retrying in 3s...")
            time.sleep(3)


_subscriber_thread = threading.Thread(target=redis_subscriber, daemon=True)
_subscriber_thread.start()


@app.get("/health")
def health():
    return {"status": "ok", "service": "delivery-service"}


@app.get("/")
def root():
    return {"service": "delivery-service", "docs": "/docs"}
