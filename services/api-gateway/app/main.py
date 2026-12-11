"""
API Gateway
===========
Single entry point for all client requests.
Responsibilities:
  1. JWT authentication (validates token, extracts user_id)
  2. Rate limiting per user via Redis
  3. Routes requests to downstream services

Port map (all internal, not exposed to client directly):
  order-service       :8001
  payment-service     :8002
  notification-service:8003
  delivery-service    :8004

Usage example (curl):
  # 1. Get a token
  curl -X POST http://localhost:8000/auth/login -d '{"username":"yashu"}' -H 'Content-Type: application/json'

  # 2. Create an order (token from step 1)
  curl -X POST http://localhost:8000/orders \\
    -H 'Authorization: Bearer <token>' \\
    -H 'Content-Type: application/json' \\
    -d '{"restaurant_id":"r1","delivery_address":"123 Main St","items":[{"item_name":"Biryani","quantity":2,"unit_price":150}]}'
"""
import logging
import os
import time

import httpx
import redis
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .middleware.auth import create_token, get_current_user_id

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Desi Khana — API Gateway",
    description="Single entry point. Handles auth, rate limiting, routing.",
    version="1.0.0",
)

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
ORDER_SERVICE = os.getenv("ORDER_SERVICE_URL", "http://localhost:8001")
PAYMENT_SERVICE = os.getenv("PAYMENT_SERVICE_URL", "http://localhost:8002")
DELIVERY_SERVICE = os.getenv("DELIVERY_SERVICE_URL", "http://localhost:8004")
NOTIFICATION_SERVICE = os.getenv("NOTIFICATION_SERVICE_URL", "http://localhost:8003")

r = redis.Redis.from_url(REDIS_URL)


# ── Rate Limiting ─────────────────────────────────────────────────────────────

def check_rate_limit(user_id: str, limit: int = 60, window_seconds: int = 60):
    """
    Sliding window rate limit: 60 requests per minute per user.
    Key: rate_limit:{user_id}  — Redis counter with TTL
    """
    key = f"rate_limit:{user_id}"
    pipe = r.pipeline()
    pipe.incr(key)
    pipe.expire(key, window_seconds)
    count, _ = pipe.execute()
    if count > limit:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded: {limit} requests per {window_seconds}s"
        )


# ── Auth ──────────────────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    username: str
    password: str = "any"  # Mock: password not checked locally


@app.post("/auth/login")
def login(payload: LoginRequest):
    """
    Mock login — always succeeds locally.
    Returns a JWT that downstream services can verify.
    """
    token = create_token(user_id=payload.username)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user_id": payload.username,
    }


# ── Proxy helper ──────────────────────────────────────────────────────────────

async def proxy(method: str, url: str, request: Request, user_id: str, **kwargs):
    """Forward a request to a downstream service, injecting the user_id header."""
    headers = dict(request.headers)
    headers["X-User-ID"] = user_id
    headers.pop("host", None)  # Let httpx set the correct Host

    start = time.time()
    async with httpx.AsyncClient(timeout=10.0) as client:
        body = await request.body()
        resp = await client.request(
            method=method,
            url=url,
            headers=headers,
            content=body,
        )
    elapsed = round((time.time() - start) * 1000)
    logger.info(f"[PROXY] {method} {url} → {resp.status_code} ({elapsed}ms)")
    return JSONResponse(content=resp.json(), status_code=resp.status_code)


# ── Order Routes ──────────────────────────────────────────────────────────────

@app.post("/orders")
async def create_order(request: Request):
    user_id = get_current_user_id(request)
    check_rate_limit(user_id)

    # Inject customer_id from the JWT into the request body
    body = await request.json()
    body["customer_id"] = user_id

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(f"{ORDER_SERVICE}/orders/", json=body)
    return JSONResponse(content=resp.json(), status_code=resp.status_code)


@app.get("/orders/{order_id}")
async def get_order(order_id: str, request: Request):
    user_id = get_current_user_id(request)
    check_rate_limit(user_id)
    return await proxy("GET", f"{ORDER_SERVICE}/orders/{order_id}", request, user_id)


@app.get("/orders")
async def list_orders(request: Request):
    user_id = get_current_user_id(request)
    check_rate_limit(user_id)
    return await proxy("GET", f"{ORDER_SERVICE}/orders/?customer_id={user_id}", request, user_id)


# ── Delivery Routes ───────────────────────────────────────────────────────────

@app.get("/delivery/{order_id}")
async def get_delivery(order_id: str, request: Request):
    user_id = get_current_user_id(request)
    check_rate_limit(user_id)
    return await proxy("GET", f"{DELIVERY_SERVICE}/delivery/{order_id}", request, user_id)


@app.get("/delivery/location/{driver_id}")
async def get_driver_location(driver_id: str, request: Request):
    user_id = get_current_user_id(request)
    check_rate_limit(user_id)
    return await proxy("GET", f"{DELIVERY_SERVICE}/delivery/location/{driver_id}", request, user_id)


# ── Notification Routes ───────────────────────────────────────────────────────

@app.get("/notifications")
async def get_my_notifications(request: Request):
    user_id = get_current_user_id(request)
    check_rate_limit(user_id)
    return await proxy(
        "GET",
        f"{NOTIFICATION_SERVICE}/notifications/customer/{user_id}",
        request,
        user_id,
    )


# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok", "service": "api-gateway"}


@app.get("/")
def root():
    return {
        "service": "api-gateway",
        "docs": "/docs",
        "endpoints": ["/auth/login", "/orders", "/delivery/{order_id}", "/notifications"],
    }
