"""Payments: Razorpay checkout + webhook, manual (cash/UPI) confirmation, premium purchases and receipts."""
import hashlib
import hmac
import json
import logging
from typing import Optional

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import BadRequest, Conflict, Forbidden, NotFound, ServiceUnavailable
from app.core.money import money
from app.core.timeutils import now_utc
from app.models import Invoice, Payment, TiffinProvider, TiffinSubscription, User
from app.services import billing_service, notification_service, premium_service

logger = logging.getLogger("nestmate.payments")


def payment_out(p: Payment) -> dict:
    return {"id": p.id, "purpose": p.purpose, "invoice_id": p.invoice_id, "amount": float(p.amount), "currency": p.currency, "gateway": p.gateway,
            "status": p.status, "paid_at": p.paid_at, "created_at": p.created_at}


def _checkout_out(p: Payment) -> dict:
    data = {"payment_id": p.id, "gateway": p.gateway, "status": p.status, "amount": float(p.amount), "currency": p.currency,
            "gateway_order_id": p.gateway_order_id, "gateway_key_id": None, "instructions": None}
    if p.gateway == "razorpay":
        data["gateway_key_id"] = settings.RAZORPAY_KEY_ID
    elif p.gateway == "manual":
        data["instructions"] = "Pay the provider directly (cash/UPI). The payment is marked as paid once they confirm receipt."
    return data


def _razorpay_create_order(amount, receipt: str, notes: dict) -> str:
    try:
        response = httpx.post("https://api.razorpay.com/v1/orders", auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET), timeout=15,
                              json={"amount": int((money(amount) * 100).to_integral_value()), "currency": settings.CURRENCY, "receipt": receipt, "notes": notes})
        response.raise_for_status()
        return response.json()["id"]
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        logger.error("Razorpay order creation failed: %s", exc)
        raise ServiceUnavailable("The payment gateway is unavailable right now. Please try again.", code="gateway_unavailable")


def _new_payment(db: Session, user: User, purpose: str, amount, invoice: Optional[Invoice], receipt: str) -> Payment:
    gateway = settings.PAYMENT_PROVIDER
    payment = Payment(user_id=user.id, purpose=purpose, invoice_id=invoice.id if invoice else None, amount=money(amount), currency=settings.CURRENCY, gateway=gateway)
    db.add(payment)
    db.flush()
    if gateway == "razorpay":
        payment.gateway_order_id = _razorpay_create_order(amount, f"{receipt}-{payment.id}", {"payment_id": str(payment.id), "purpose": purpose})
    return payment


def checkout_invoice(db: Session, user: User, invoice_id: int) -> Payment:
    invoice = db.get(Invoice, invoice_id)
    if not invoice or invoice.user_id != user.id:
        raise NotFound("Invoice not found")
    if invoice.status != "open":
        raise Conflict(f"This invoice is {invoice.status}", code="invalid_state")
    # refresh the amount so the latest credits/refunds are reflected
    computed = billing_service.compute(db, db.get(TiffinSubscription, invoice.subscription_id), invoice.period_start, invoice.period_end)
    billing_service._apply(invoice, computed)
    existing = db.query(Payment).filter(Payment.invoice_id == invoice.id, Payment.status == "created", Payment.user_id == user.id).first()
    if existing and money(existing.amount) == money(invoice.total):
        db.commit()
        return existing
    if money(invoice.total) == 0:
        payment = Payment(user_id=user.id, purpose="invoice", invoice_id=invoice.id, amount=money(0), currency=invoice.currency, gateway="credit")
        db.add(payment)
        db.flush()
        settle(db, payment, note="Covered by wallet credit")
        db.commit()
        return payment
    payment = _new_payment(db, user, "invoice", invoice.total, invoice, f"inv-{invoice.id}")
    db.commit()
    return payment


def checkout_premium(db: Session, user: User) -> Payment:
    existing = db.query(Payment).filter(Payment.user_id == user.id, Payment.purpose == "premium", Payment.status == "created").first()
    if existing:
        return existing
    payment = _new_payment(db, user, "premium", settings.PREMIUM_PRICE_MONTHLY, None, f"prem-{user.id}")
    db.commit()
    return payment


def settle(db: Session, payment: Payment, gateway_payment_id: Optional[str] = None, note: Optional[str] = None) -> None:
    """Mark a payment as succeeded and apply its effects. Idempotent (no commit)."""
    if payment.status == "succeeded":
        return
    payment.status, payment.paid_at = "succeeded", now_utc()
    if gateway_payment_id:
        payment.gateway_payment_id = gateway_payment_id
    if note:
        payment.method_note = note[:120]
    if payment.purpose == "invoice":
        invoice = db.get(Invoice, payment.invoice_id)
        if invoice.status != "paid":
            billing_service.consume_credits(db, invoice)
            invoice.status, invoice.paid_at = "paid", now_utc()
            provider = db.get(TiffinProvider, invoice.provider_id)
            notification_service.notify(db, provider.user_id, "payment_received", "Payment received",
                                        f"Invoice #{invoice.id} ({invoice.period_start:%d %b} - {invoice.period_end:%d %b}) was paid.", {"invoice_id": invoice.id})
        notification_service.notify(db, payment.user_id, "payment_success", "Payment successful", f"Your payment of {payment.currency} {payment.amount} was received.", {"payment_id": payment.id})
    elif payment.purpose == "premium":
        premium_service.activate(db, payment.user_id, payment.id)
        notification_service.notify(db, payment.user_id, "premium_active", "Welcome to Nestmate Premium", "Unlimited swipes, Who liked me and more are now unlocked.", {"payment_id": payment.id})


def verify_razorpay(db: Session, user: User, order_id: str, payment_id: str, signature: str) -> Payment:
    payment = db.query(Payment).filter(Payment.gateway_order_id == order_id, Payment.user_id == user.id, Payment.gateway == "razorpay").first()
    if not payment:
        raise NotFound("Payment not found")
    expected = hmac.new(settings.RAZORPAY_KEY_SECRET.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        payment.status, payment.failure_reason = ("failed" if payment.status != "succeeded" else payment.status), "signature_mismatch"
        db.commit()
        raise BadRequest("Payment signature verification failed", code="invalid_signature")
    settle(db, payment, gateway_payment_id=payment_id)
    db.commit()
    return payment


def handle_razorpay_webhook(db: Session, raw_body: bytes, signature: str) -> dict:
    if not settings.RAZORPAY_WEBHOOK_SECRET:
        raise ServiceUnavailable("Webhook secret is not configured", code="webhook_not_configured")
    expected = hmac.new(settings.RAZORPAY_WEBHOOK_SECRET.encode(), raw_body, hashlib.sha256).hexdigest()
    if not signature or not hmac.compare_digest(expected, signature):
        raise Forbidden("Invalid webhook signature", code="invalid_signature")
    try:
        event = json.loads(raw_body)
    except ValueError:
        raise BadRequest("Malformed webhook body")
    entity = ((event.get("payload") or {}).get("payment") or {}).get("entity") or {}
    order_id, pay_id = entity.get("order_id"), entity.get("id")
    payment = db.query(Payment).filter(Payment.gateway_order_id == order_id).first() if order_id else None
    if payment is None:
        return {"handled": False}
    if event.get("event") in ("payment.captured", "order.paid"):
        settle(db, payment, gateway_payment_id=pay_id)
    elif event.get("event") == "payment.failed" and payment.status == "created":
        payment.status, payment.failure_reason = "failed", (entity.get("error_description") or "payment failed")[:255]
    db.commit()
    return {"handled": True}


def confirm_manual(db: Session, actor: User, payment_id: int, note: Optional[str]) -> Payment:
    payment = db.get(Payment, payment_id)
    if not payment or payment.gateway != "manual":
        raise NotFound("Payment not found")
    if payment.status != "created":
        raise Conflict(f"This payment is already {payment.status}", code="invalid_state")
    allowed = actor.role == "admin"
    if not allowed and payment.purpose == "invoice":
        invoice = db.get(Invoice, payment.invoice_id)
        provider = db.query(TiffinProvider).filter(TiffinProvider.user_id == actor.id).first()
        allowed = bool(provider and invoice and invoice.provider_id == provider.id)
    if not allowed:
        raise Forbidden("Only the tiffin provider (or an admin) can confirm this payment")
    settle(db, payment, note=note or "confirmed manually")
    db.commit()
    return payment


def list_payments(db: Session, user: User) -> list[Payment]:
    return db.query(Payment).filter(Payment.user_id == user.id).order_by(Payment.id.desc()).all()


def receipt(db: Session, user: User, payment_id: int) -> dict:
    payment = db.get(Payment, payment_id)
    if not payment or (payment.user_id != user.id and user.role != "admin"):
        raise NotFound("Payment not found")
    if payment.status != "succeeded":
        raise Conflict("A receipt is only available for successful payments", code="invalid_state")
    payer = db.get(User, payment.user_id)
    invoice = db.get(Invoice, payment.invoice_id) if payment.invoice_id else None
    description = "Nestmate Premium membership" if payment.purpose == "premium" else f"Tiffin invoice #{invoice.id} ({invoice.period_start} to {invoice.period_end})"
    return {"receipt_number": f"NM-{payment.paid_at:%Y%m}-{payment.id:06d}", "payment": payment_out(payment),
            "payer": {"id": payer.id, "name": payer.full_name, "email": payer.email, "phone": payer.phone},
            "invoice": billing_service.invoice_out(invoice) if invoice else None, "description": description}
