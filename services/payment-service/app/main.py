"""
Payment Service
===============
Responsibilities:
  1. Process payments via POST /payments (HTTP API)
  2. Subscribe to Redis channel 'events:order_created'
     → automatically process payment when order comes in
  3. Publish 'events:payment_completed' so delivery-service can assign a driver

Local dev: payments always succeed (mock Stripe).
Production: replace _process_payment() with real Stripe SDK call.
"""
import json
import logging
import os
import threading

import redis
from dotenv import load_dotenv
from fastapi import FastAPI

from .database import engine, Base, SessionLocal
from .models import Payment, PaymentStatus
from .routes.payments import router as payments_router

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Desi Khana — Payment Service",
    description="Processes payments. Subscribes to order events via Redis.",
    version="1.0.0",
)

app.include_router(payments_router)

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")


# ─── Redis Event Subscriber ──────────────────────────────────────────────────

def handle_order_created(event_data: dict):
    """
    Called when order-service publishes 'events:order_created'.
    Creates a payment record and notifies downstream services.
    """
    order_id = event_data.get("order_id")
    customer_id = event_data.get("customer_id")
    amount = event_data.get("total_amount")

    logger.info(f"[EVENT] order_created received — order_id={order_id}, amount={amount}")

    db = SessionLocal()
    try:
        # Idempotency check
        existing = db.query(Payment).filter(Payment.order_id == order_id).first()
        if existing:
            logger.info(f"Payment already exists for order {order_id}, skipping")
            return

        payment = Payment(
            order_id=order_id,
            customer_id=customer_id,
            amount=amount,
            status=PaymentStatus.SUCCESS,  # Mock: always succeeds
        )
        db.add(payment)
        db.commit()
        db.refresh(payment)

        # Publish payment_completed event
        r = redis.Redis.from_url(REDIS_URL)
        completed_event = {
            "event": "payment_completed",
            "order_id": order_id,
            "payment_id": payment.id,
            "customer_id": customer_id,
            "amount": amount,
            "delivery_address": event_data.get("delivery_address"),
        }
        r.publish("events:payment_completed", json.dumps(completed_event))
        logger.info(f"[EVENT] payment_completed published for order {order_id}")

    except Exception as e:
        logger.error(f"Error processing payment event: {e}")
        db.rollback()
    finally:
        db.close()


def redis_subscriber():
    """Background thread — listens to Redis channels indefinitely. Retries on connection failure."""
    import time
    while True:
        try:
            logger.info("Connecting to Redis...")
            r = redis.Redis.from_url(REDIS_URL)
            r.ping()  # Test connection
            pubsub = r.pubsub()
            pubsub.subscribe("events:order_created")
            logger.info("Subscribed to: events:order_created")

            for message in pubsub.listen():
                if message["type"] == "message":
                    try:
                        data = json.loads(message["data"])
                        if data.get("event") == "order_created":
                            handle_order_created(data)
                    except Exception as e:
                        logger.error(f"Error handling message: {e}")
        except Exception as e:
            logger.error(f"Redis subscriber error: {e}. Retrying in 3s...")
            time.sleep(3)


# Start subscriber in background thread on module load
_subscriber_thread = threading.Thread(target=redis_subscriber, daemon=True)
_subscriber_thread.start()


# ─── Health ───────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok", "service": "payment-service"}


@app.get("/")
def root():
    return {"service": "payment-service", "docs": "/docs"}
