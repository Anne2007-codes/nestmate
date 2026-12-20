from typing import List

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models import User
from app.schemas.billing import CheckoutOut, ManualConfirmIn, PaymentOut, RazorpayVerifyIn, ReceiptOut
from app.services import payment_service

router = APIRouter(prefix="/payments", tags=["Payments"])


@router.post("/invoices/{invoice_id}/checkout", response_model=CheckoutOut, summary="Start paying your own invoice")
def checkout_invoice(invoice_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return payment_service._checkout_out(payment_service.checkout_invoice(db, user, invoice_id))


@router.post("/premium/checkout", response_model=CheckoutOut, summary="Start buying Nestmate Premium")
def checkout_premium(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return payment_service._checkout_out(payment_service.checkout_premium(db, user))


@router.post("/razorpay/verify", response_model=PaymentOut, summary="Verify the Razorpay checkout result")
def verify(body: RazorpayVerifyIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return payment_service.payment_out(payment_service.verify_razorpay(db, user, body.razorpay_order_id, body.razorpay_payment_id, body.razorpay_signature))


@router.post("/razorpay/webhook", include_in_schema=True, summary="Razorpay server-to-server webhook")
async def webhook(request: Request, x_razorpay_signature: str = Header(default=""), db: Session = Depends(get_db)):
    from fastapi.concurrency import run_in_threadpool
    body = await request.body()
    return await run_in_threadpool(payment_service.handle_razorpay_webhook, db, body, x_razorpay_signature)


@router.post("/{payment_id}/confirm", response_model=PaymentOut, summary="Provider/admin confirms a cash or UPI payment (manual mode)")
def confirm(payment_id: int, body: ManualConfirmIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return payment_service.payment_out(payment_service.confirm_manual(db, user, payment_id, body.method_note))


@router.get("", response_model=List[PaymentOut])
def my_payments(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [payment_service.payment_out(p) for p in payment_service.list_payments(db, user)]


@router.get("/{payment_id}/receipt", response_model=ReceiptOut)
def receipt(payment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return payment_service.receipt(db, user, payment_id)
