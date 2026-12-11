"""
Notification Service
====================
Subscribes to ALL events and logs them as notifications.
In production: sends actual SMS (Twilio), email (SendGrid), push (Firebase).
Locally: just prints to log and stores in DB — good enough to see the event flow.

Subscribed channels:
  - events:order_created     → "Your order has been placed!"
  - events:payment_completed → "Payment confirmed! Preparing your food..."
  - events:driver_assigned   → "Your driver is on the way!"
"""
import json
import logging
import os
import threading

import redis
from dotenv import load_dotenv
from fastapi import FastAPI

from .database import engine, Base, SessionLocal
from .models import Notification
from .routes.notifications import router as notifications_router

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Desi Khana — Notification Service",
    description="Listens to all events and sends notifications to customers.",
    version="1.0.0",
)

app.include_router(notifications_router)

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")

EVENT_MESSAGES = {
    "order_created": "🍛 Your order has been placed! We're waiting for restaurant confirmation.",
    "payment_completed": "✅ Payment confirmed! The restaurant is now preparing your food.",
    "driver_assigned": "🛵 A driver has been assigned and is heading to pick up your order!",
}


def save_and_send_notification(event_type: str, order_id: str, customer_id: str):
    """
    Mock notification sender.
    Production: replace logger.info() with Twilio SMS / SendGrid email calls.
    """
    message = EVENT_MESSAGES.get(event_type, f"Update on your order: {event_type}")

    # Log it (mock send)
    logger.info(f"[NOTIFY] SMS → customer {customer_id}: {message}")

    # Store in DB for audit trail
    db = SessionLocal()
    try:
        notification = Notification(
            order_id=order_id,
            customer_id=customer_id,
            channel="sms",
            event_type=event_type,
            message=message,
        )
        db.add(notification)
        db.commit()
    except Exception as e:
        logger.error(f"Failed to save notification: {e}")
        db.rollback()
    finally:
        db.close()


def redis_subscriber():
    """Background thread — subscribes to all event channels. Retries on failure."""
    import time
    while True:
        try:
            logger.info("Connecting to Redis...")
            r = redis.Redis.from_url(REDIS_URL)
            r.ping()
            pubsub = r.pubsub()
            pubsub.subscribe(
                "events:order_created",
                "events:payment_completed",
                "events:driver_assigned",
            )
            logger.info("Subscribed to: events:order_created, events:payment_completed, events:driver_assigned")

            for message in pubsub.listen():
                if message["type"] != "message":
                    continue
                try:
                    data = json.loads(message["data"])
                    event_type = data.get("event")
                    order_id = data.get("order_id")
                    customer_id = data.get("customer_id")

                    if event_type and order_id and customer_id:
                        save_and_send_notification(event_type, order_id, customer_id)
                except Exception as e:
                    logger.error(f"Error processing notification event: {e}")
        except Exception as e:
            logger.error(f"Redis subscriber error: {e}. Retrying in 3s...")
            time.sleep(3)


_subscriber_thread = threading.Thread(target=redis_subscriber, daemon=True)
_subscriber_thread.start()


@app.get("/health")
def health():
    return {"status": "ok", "service": "notification-service"}


@app.get("/")
def root():
    return {"service": "notification-service", "docs": "/docs"}
