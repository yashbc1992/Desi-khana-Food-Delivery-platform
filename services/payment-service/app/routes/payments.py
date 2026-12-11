import logging
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Payment, PaymentStatus
from ..schemas import PaymentCreate, PaymentResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/payments", tags=["payments"])


@router.post("/", response_model=PaymentResponse, status_code=201)
def process_payment(payload: PaymentCreate, db: Session = Depends(get_db)):
    """
    Process a payment for an order.
    In production: calls Stripe/Klarna/Swish API here.
    Locally: always succeeds (mock).
    """
    # Idempotency — don't double-charge
    existing = db.query(Payment).filter(Payment.order_id == payload.order_id).first()
    if existing:
        return existing

    payment = Payment(
        order_id=payload.order_id,
        customer_id=payload.customer_id,
        amount=payload.amount,
        payment_method=payload.payment_method,
        status=PaymentStatus.SUCCESS,  # Mock: always succeeds locally
    )
    db.add(payment)
    db.commit()
    db.refresh(payment)

    logger.info(f"Payment {payment.id} processed for order {payment.order_id} — {payment.status}")
    return payment


@router.get("/{order_id}", response_model=PaymentResponse)
def get_payment_by_order(order_id: str, db: Session = Depends(get_db)):
    payment = db.query(Payment).filter(Payment.order_id == order_id).first()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found for this order")
    return payment
