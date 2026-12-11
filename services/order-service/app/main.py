import logging
import os

from fastapi import FastAPI
from dotenv import load_dotenv

from .database import engine, Base
from .routes.orders import router as orders_router

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)

# Create tables on startup (use Alembic in production)
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Desi Khana — Order Service",
    description="Manages orders lifecycle. Publishes events to Redis on order creation.",
    version="1.0.0",
)

app.include_router(orders_router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "order-service"}


@app.get("/")
def root():
    return {
        "service": "order-service",
        "docs": "/docs",
        "health": "/health",
    }
