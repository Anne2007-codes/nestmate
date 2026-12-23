"""Provider dashboard: grouped delivery board, status updates, refunds, subscribers and stats."""
from collections import OrderedDict
from datetime import date, datetime, time
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.exceptions import Conflict, Forbidden, NotFound
from app.core.timeutils import LOCAL_TZ, now_utc, today_local
from app.models import (
    DeliveryEvent, Invoice, MealOrder, RefundRequest, TiffinProvider, TiffinSubscription, User,
)
from app.services import billing_service, notification_service, subscription_service

BOARD_STATUSES = ["scheduled", "preparing", "out_for_delivery", "delivered", "not_delivered"]
TRANSITIONS = {
    "preparing": {"scheduled"},
    "out_for_delivery": {"scheduled", "preparing"},
    "delivered": {"scheduled", "preparing", "out_for_delivery", "not_delivered"},
    "not_delivered": {"scheduled", "preparing", "out_for_delivery"},
}


def orders_board(db: Session, provider: TiffinProvider, day: date, meal_type: Optional[str], group_by: str) -> dict:
    query = (db.query(MealOrder, TiffinSubscription, User)
             .join(TiffinSubscription, TiffinSubscription.id == MealOrder.subscription_id)
             .join(User, User.id == MealOrder.user_id)
             .filter(MealOrder.provider_id == provider.id, MealOrder.service_date == day, MealOrder.status.in_(BOARD_STATUSES)))
    if meal_type:
        query = query.filter(MealOrder.meal_type == meal_type)
    groups: "OrderedDict[tuple, dict]" = OrderedDict()
    by_diet: dict[str, int] = {}
    total = 0
    for order, sub, user in query.order_by(TiffinSubscription.locality, TiffinSubscription.building, MealOrder.meal_type, MealOrder.id).all():
        key = (sub.building or "Unspecified building", sub.locality or "") if group_by == "building" else (sub.locality or "Unspecified locality", "")
        group = groups.setdefault(key, {"building": key[0] if group_by == "building" else None, "locality": key[1] if group_by == "building" else key[0],
                                        "total_meals": 0, "orders": []})
        group["total_meals"] += order.quantity
        group["orders"].append({
            "order_id": order.id, "customer_name": user.full_name, "meal_type": order.meal_type, "diet": order.diet, "spice_level": order.spice_level,
            "allergies": order.allergies or [], "quantity": order.quantity, "is_guest": order.is_guest, "status": order.status,
            "delivery_address": sub.delivery_address, "delivery_notes": sub.delivery_notes,
            "dish": order.menu_item.title if order.menu_item else None,
        })
        by_diet[order.diet] = by_diet.get(order.diet, 0) + order.quantity
        total += order.quantity
    return {"date": day, "total_meals": total, "by_diet": by_diet, "groups": list(groups.values())}


def update_status(db: Session, provider: TiffinProvider, order_ids: list[int], status: str, note: Optional[str], actor: User) -> dict:
    updated, failed = [], []
    today = today_local()
    for order in db.query(MealOrder).filter(MealOrder.id.in_(order_ids)).all():
        if order.provider_id != provider.id:
            failed.append({"order_id": order.id, "reason": "Order does not belong to this provider"})
        elif order.service_date > today:
            failed.append({"order_id": order.id, "reason": "Cannot update an order before its service date"})
        elif order.status not in TRANSITIONS[status]:
            failed.append({"order_id": order.id, "reason": f"Cannot move from {order.status} to {status}"})
        else:
            order.status = status
            if status == "delivered":
                order.delivered_at = now_utc()
            db.add(DeliveryEvent(order_id=order.id, status=status, note=note, created_by=actor.id))
            texts = {"preparing": "Your meal is being prepared.", "out_for_delivery": "Your meal is on the way.",
                     "delivered": "Your meal was delivered. Enjoy!", "not_delivered": "We could not deliver your meal. You will not be charged; you can also request a refund if you already paid."}
            notification_service.notify(db, order.user_id, "delivery", f"{order.meal_type.title()} update", texts[status], {"order_id": order.id, "status": status})
            updated.append(order.id)
    found = {o for o in updated} | {f["order_id"] for f in failed}
    failed.extend({"order_id": oid, "reason": "Order not found"} for oid in order_ids if oid not in found)
    db.commit()
    return {"updated": updated, "failed": failed}


def list_refunds(db: Session, provider: TiffinProvider, status: Optional[str]) -> list[RefundRequest]:
    query = db.query(RefundRequest).filter(RefundRequest.provider_id == provider.id)
    if status:
        query = query.filter(RefundRequest.status == status)
    return query.order_by(RefundRequest.id.desc()).all()


def resolve_refund(db: Session, actor: User, refund_id: int, approve: bool, note: Optional[str]) -> RefundRequest:
    refund = db.get(RefundRequest, refund_id)
    if not refund:
        raise NotFound("Refund request not found")
    if actor.role != "admin":
        provider = db.query(TiffinProvider).filter(TiffinProvider.user_id == actor.id).first()
        if not provider or provider.id != refund.provider_id:
            raise NotFound("Refund request not found")
    if refund.status != "pending":
        raise Conflict(f"This refund is already {refund.status}", code="invalid_state")
    refund.status = "approved" if approve else "rejected"
    refund.resolution_note, refund.resolved_by, refund.resolved_at = note, actor.id, now_utc()
    outcome = billing_service.apply_refund(db, refund) if approve else None
    notification_service.notify(db, refund.user_id, "refund_resolved", f"Refund {refund.status}",
                                note or ("Your refund was approved." if approve else "Your refund request was declined."), {"refund_id": refund.id, "outcome": outcome})
    db.commit()
    return refund


def subscribers(db: Session, provider: TiffinProvider) -> list[dict]:
    rows = (db.query(TiffinSubscription, User).join(User, User.id == TiffinSubscription.user_id)
            .join(subscription_service.TiffinPlan, subscription_service.TiffinPlan.id == TiffinSubscription.plan_id)
            .filter(subscription_service.TiffinPlan.provider_id == provider.id, TiffinSubscription.status.in_(subscription_service.OPEN_STATUSES)).all())
    return [{"subscription_id": s.id, "customer_name": u.full_name, "plan_name": s.plan.name, "status": s.status, "diet": s.diet, "meals": s.meals,
             "locality": s.locality, "building": s.building, "flat_id": s.flat_id} for s, u in rows]


def dashboard(db: Session, provider: TiffinProvider) -> dict:
    today = today_local()
    meals_today = db.query(func.coalesce(func.sum(MealOrder.quantity), 0)).filter(
        MealOrder.provider_id == provider.id, MealOrder.service_date == today, MealOrder.status.in_(BOARD_STATUSES)).scalar()
    first = datetime.combine(today.replace(day=1), time.min, tzinfo=LOCAL_TZ)
    revenue = db.query(func.coalesce(func.sum(Invoice.total), 0)).filter(Invoice.provider_id == provider.id, Invoice.status == "paid", Invoice.paid_at >= first).scalar()
    return {
        "meals_today": int(meals_today), "active_subscribers": len(subscribers(db, provider)),
        "pending_refunds": db.query(RefundRequest).filter(RefundRequest.provider_id == provider.id, RefundRequest.status == "pending").count(),
        "open_invoices_total": float(db.query(func.coalesce(func.sum(Invoice.total), 0)).filter(Invoice.provider_id == provider.id, Invoice.status == "open").scalar()),
        "revenue_this_month": float(revenue), "rating_avg": provider.rating_avg, "rating_count": provider.rating_count,
        "fssai_status": provider.fssai_status, "hygiene_badge": provider.hygiene_badge,
    }


def provider_invoices(db: Session, provider: TiffinProvider, status: Optional[str]) -> list[Invoice]:
    query = db.query(Invoice).filter(Invoice.provider_id == provider.id)
    if status:
        query = query.filter(Invoice.status == status)
    return query.order_by(Invoice.id.desc()).limit(200).all()
