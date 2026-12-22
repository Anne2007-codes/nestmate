"""Invoices: per-person billing from the meals actually due, flat group discounts and wallet credits."""
from collections import OrderedDict
from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import BadRequest, Conflict, Forbidden, NotFound
from app.core.money import money
from app.models.enums import BILLABLE_ORDER_STATUSES
from app.core.timeutils import month_bounds, now_utc, today_local
from app.models import Credit, Invoice, MealOrder, RefundRequest, TiffinProvider, TiffinSubscription, User


def group_discount_pct(db: Session, sub: TiffinSubscription) -> float:
    plan = sub.plan
    if not sub.flat_id or plan.group_discount_pct <= 0:
        return 0.0
    subscribers = (db.query(func.count(TiffinSubscription.id))
                   .join(TiffinPlan_, TiffinPlan_.id == TiffinSubscription.plan_id)
                   .filter(TiffinSubscription.flat_id == sub.flat_id, TiffinPlan_.provider_id == plan.provider_id,
                           TiffinSubscription.status.in_(["active", "paused"])).scalar())
    return plan.group_discount_pct if subscribers >= plan.group_min_subscribers else 0.0


from app.models import TiffinPlan as TiffinPlan_  # noqa: E402  (kept near its only use)


def available_credit(db: Session, user_id: int, provider_id: int) -> Decimal:
    total = db.query(func.coalesce(func.sum(Credit.remaining), 0)).filter(Credit.user_id == user_id, Credit.provider_id == provider_id).scalar()
    return money(total)


def compute(db: Session, sub: TiffinSubscription, start: date, end: date) -> dict:
    orders = (db.query(MealOrder).filter(MealOrder.subscription_id == sub.id, MealOrder.service_date.between(start, end),
                                         MealOrder.status.in_(BILLABLE_ORDER_STATUSES)).all())
    grouped: "OrderedDict[tuple, dict]" = OrderedDict()
    for order in sorted(orders, key=lambda o: (o.is_guest, o.is_trial, o.meal_type, float(o.unit_price))):
        key = (order.meal_type, money(order.unit_price), order.is_guest, order.is_trial)
        line = grouped.setdefault(key, {"meals": 0})
        line["meals"] += order.quantity
    lines, subtotal, discountable = [], Decimal(0), Decimal(0)
    for (meal, price, guest, trial), info in grouped.items():
        amount = money(price * info["meals"])
        label = f"{meal.title()}{' (guest)' if guest else ''}{' (trial)' if trial else ''}"
        lines.append({"description": label, "meal_type": meal, "unit_price": float(price), "meals": info["meals"], "amount": float(amount),
                      "is_guest": guest, "is_trial": trial})
        subtotal += amount
        if not guest and not trial:
            discountable += amount
    pct = group_discount_pct(db, sub)
    discount = money(discountable * Decimal(str(pct)) / 100) if pct else Decimal("0.00")
    after_discount = subtotal - discount
    credit = min(after_discount, available_credit(db, sub.user_id, sub.plan.provider_id))
    return {
        "subscription_id": sub.id, "provider_id": sub.plan.provider_id, "period_start": start, "period_end": end, "line_items": lines,
        "subtotal": float(subtotal), "discount_pct": pct, "discount_amount": float(discount), "credit_applied": float(credit),
        "total": float(after_discount - credit), "currency": settings.CURRENCY,
    }


def estimate_month(db: Session, sub: TiffinSubscription, year: int, month: int) -> dict:
    start, end = month_bounds(year, month)
    result = compute(db, sub, start, end)
    result.update(id=None, status="estimate", paid_at=None)
    return result


def invoice_out(invoice: Invoice) -> dict:
    return {
        "id": invoice.id, "subscription_id": invoice.subscription_id, "provider_id": invoice.provider_id, "period_start": invoice.period_start,
        "period_end": invoice.period_end, "line_items": invoice.line_items, "subtotal": float(invoice.subtotal), "discount_pct": invoice.discount_pct,
        "discount_amount": float(invoice.discount_amount), "credit_applied": float(invoice.credit_applied), "total": float(invoice.total),
        "currency": invoice.currency, "status": invoice.status, "paid_at": invoice.paid_at,
    }


def _apply(invoice: Invoice, computed: dict) -> None:
    for key in ("line_items", "subtotal", "discount_pct", "discount_amount", "credit_applied", "total", "currency"):
        setattr(invoice, key, computed[key])


def generate_invoice(db: Session, sub: TiffinSubscription, start: date, end: date, *, strict: bool = True) -> Optional[Invoice]:
    if end > today_local():
        raise BadRequest("Invoices cover completed days only; choose a period ending today or earlier", code="period_in_future")
    same = db.query(Invoice).filter(Invoice.subscription_id == sub.id, Invoice.period_start == start, Invoice.period_end == end).first()
    if same and same.status == "paid":
        return same
    overlap = (db.query(Invoice).filter(Invoice.subscription_id == sub.id, Invoice.status != "void", Invoice.period_start <= end, Invoice.period_end >= start)
               .filter(Invoice.id != (same.id if same else -1)).first())
    if overlap:
        if strict:
            raise Conflict(f"This period overlaps invoice #{overlap.id} ({overlap.period_start} to {overlap.period_end})", code="invoice_overlap")
        return None
    computed = compute(db, sub, start, end)
    if computed["subtotal"] == 0:
        if strict:
            raise BadRequest("There is nothing to bill for this period", code="nothing_to_bill")
        return None
    if same:
        if same.status == "void":
            same.status = "open"
        invoice = same
    else:
        invoice = Invoice(subscription_id=sub.id, user_id=sub.user_id, provider_id=sub.plan.provider_id, period_start=start, period_end=end, status="open")
        db.add(invoice)
    _apply(invoice, computed)
    db.flush()
    return invoice


def create_invoice_for_user(db: Session, user: User, sub_id: int, start: date, end: date) -> Invoice:
    sub = db.get(TiffinSubscription, sub_id)
    if not sub or sub.user_id != user.id:
        raise NotFound("Subscription not found")
    invoice = generate_invoice(db, sub, start, end)
    db.commit()
    return invoice


def get_invoice(db: Session, user: User, invoice_id: int) -> Invoice:
    invoice = db.get(Invoice, invoice_id)
    if not invoice:
        raise NotFound("Invoice not found")
    allowed = invoice.user_id == user.id or user.role == "admin"
    if not allowed and user.role == "provider":
        provider = db.query(TiffinProvider).filter(TiffinProvider.user_id == user.id).first()
        allowed = bool(provider and provider.id == invoice.provider_id)
    if not allowed:
        raise NotFound("Invoice not found")
    return invoice


def list_invoices(db: Session, user: User, status: Optional[str], subscription_id: Optional[int]) -> list[Invoice]:
    query = db.query(Invoice).filter(Invoice.user_id == user.id)
    if status:
        query = query.filter(Invoice.status == status)
    if subscription_id:
        query = query.filter(Invoice.subscription_id == subscription_id)
    return query.order_by(Invoice.period_end.desc(), Invoice.id.desc()).all()


def consume_credits(db: Session, invoice: Invoice) -> None:
    remaining = money(invoice.credit_applied)
    if remaining <= 0:
        return
    for credit in db.query(Credit).filter(Credit.user_id == invoice.user_id, Credit.provider_id == invoice.provider_id, Credit.remaining > 0).order_by(Credit.id).all():
        take = min(money(credit.remaining), remaining)
        credit.remaining = money(credit.remaining) - take
        remaining -= take
        if remaining <= 0:
            break


def apply_refund(db: Session, refund: RefundRequest) -> str:
    """After an approved refund: reduce an open invoice, or issue wallet credit if the meal was already paid for."""
    order = refund.order
    order.status = "refunded"
    invoice = (db.query(Invoice).filter(Invoice.subscription_id == order.subscription_id, Invoice.status != "void",
                                        Invoice.period_start <= order.service_date, Invoice.period_end >= order.service_date).first())
    if invoice and invoice.status == "paid":
        db.add(Credit(user_id=refund.user_id, provider_id=refund.provider_id, amount=refund.amount, remaining=refund.amount,
                      reason=f"Refund for {order.meal_type} on {order.service_date}", refund_request_id=refund.id))
        return "credit_issued"
    if invoice and invoice.status == "open":
        db.flush()
        computed = compute(db, order.subscription, invoice.period_start, invoice.period_end)
        _apply(invoice, computed)
        return "invoice_adjusted"
    return "not_billed"


def credit_balance(db: Session, user: User) -> list[dict]:
    rows = (db.query(Credit.provider_id, func.sum(Credit.remaining)).filter(Credit.user_id == user.id, Credit.remaining > 0).group_by(Credit.provider_id).all())
    out = []
    for provider_id, amount in rows:
        provider = db.get(TiffinProvider, provider_id)
        out.append({"provider_id": provider_id, "provider_name": provider.business_name, "balance": float(money(amount)), "currency": settings.CURRENCY})
    return out
