"""Tiffin subscriptions, meal orders, skip/swap/pause rules, guest meals, refunds and flat plans."""
import logging
from datetime import date, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import BadRequest, Conflict, Forbidden, NotFound
from app.core.timeutils import LOCAL_TZ, cutoff_datetime, daterange, meal_datetime, now_utc, today_local
from app.models import (
    DeliveryEvent, FlatMember, MealOrder, MenuItem, RefundRequest, SubscriptionPause, TiffinPlan, TiffinProvider,
    TiffinSubscription, User,
)
from app.services import catalog_service, flat_service, notification_service, premium_service

logger = logging.getLogger("nestmate.tiffin")

OPEN_STATUSES = ("trial", "active", "paused")
MODIFIABLE_ORDER_STATUSES = ("scheduled", "skipped")


# ------------------------------------------------------------------ helpers

def pause_covers(sub: TiffinSubscription, day: date) -> bool:
    return any(p.start_date <= day and (p.end_date is None or day <= p.end_date) for p in sub.pauses)


def refresh_status(sub: TiffinSubscription) -> None:
    if sub.status in ("active", "paused"):
        sub.status = "paused" if pause_covers(sub, today_local()) else "active"


def order_cutoff(order: MealOrder):
    return cutoff_datetime(order.service_date, order.meal_type, order.subscription.plan.cutoff_hours)


def cutoff_passed(order: MealOrder) -> bool:
    return order_cutoff(order) <= now_utc()


def ensure_before_cutoff(order: MealOrder, action: str) -> None:
    cutoff = order_cutoff(order)
    if cutoff <= now_utc():
        local = cutoff.astimezone(LOCAL_TZ).strftime("%d %b, %I:%M %p")
        raise Conflict(f"The cutoff for this {order.meal_type} ({local}) has passed, so the {action} cannot apply to this meal.",
                       code="cutoff_passed", details={"order_id": order.id, "cutoff_at": cutoff.isoformat()})


def _allergen_conflict(item: MenuItem, allergies: list) -> bool:
    return bool(set(a.lower() for a in allergies or []) & set(item.allergens or []))


def pick_menu_item(db: Session, provider_id: int, day: date, meal: str, diet: str, allergies: list, premium: bool) -> Optional[MenuItem]:
    items = db.query(MenuItem).filter(MenuItem.provider_id == provider_id, MenuItem.menu_date == day, MenuItem.meal_type == meal,
                                      MenuItem.diet_type == diet).order_by(MenuItem.id).all()
    if not premium:
        items = [i for i in items if not (i.is_festival or i.is_fasting)]
    else:
        items.sort(key=lambda i: not (i.is_festival or i.is_fasting))
    for item in items:
        if not _allergen_conflict(item, allergies):
            return item
    return None


def sync_menu_to_orders(db: Session, provider_id: int, dates: set) -> int:
    """Fill the menu for upcoming orders that do not have one yet."""
    if not dates:
        return 0
    orders = db.query(MealOrder).filter(MealOrder.provider_id == provider_id, MealOrder.service_date.in_(dates),
                                        MealOrder.menu_item_id.is_(None), MealOrder.status.in_(["scheduled", "paused"])).all()
    premium_cache: dict[int, bool] = {}
    filled = 0
    for order in orders:
        premium = premium_cache.setdefault(order.user_id, premium_service.is_premium(db, order.user_id))
        item = pick_menu_item(db, provider_id, order.service_date, order.meal_type, order.diet, order.allergies, premium)
        if item:
            order.menu_item_id = item.id
            filled += 1
    return filled


def generate_orders(db: Session, sub: TiffinSubscription, start: date, end: date) -> int:
    """Create missing meal orders for [start, end]. Idempotent."""
    if sub.status in ("cancelled", "expired"):
        return 0
    plan = sub.plan
    premium = premium_service.is_premium(db, sub.user_id)
    existing = {(o.service_date, o.meal_type) for o in db.query(MealOrder.service_date, MealOrder.meal_type)
                .filter(MealOrder.subscription_id == sub.id, MealOrder.is_guest.is_(False), MealOrder.service_date.between(start, end)).all()}
    now = now_utc()
    created = 0
    for day in daterange(max(start, sub.start_date), end):
        if sub.status == "trial" and sub.trial_ends_on and day > sub.trial_ends_on:
            break
        if sub.days_per_week == 6 and day.weekday() == 6:
            continue
        for meal in sub.meals:
            if (day, meal) in existing or cutoff_datetime(day, meal, plan.cutoff_hours) <= now:
                continue
            trial = sub.status == "trial"
            price = plan.trial_price_per_meal if trial and plan.trial_price_per_meal is not None else plan.price_per_meal
            item = pick_menu_item(db, plan.provider_id, day, meal, sub.diet, sub.allergies, premium)
            db.add(MealOrder(
                subscription_id=sub.id, user_id=sub.user_id, provider_id=plan.provider_id, plan_id=plan.id, service_date=day, meal_type=meal,
                menu_item_id=item.id if item else None, status="paused" if pause_covers(sub, day) else "scheduled", unit_price=price,
                is_trial=trial, diet=sub.diet, spice_level=sub.spice_level, allergies=list(sub.allergies or []),
            ))
            created += 1
    return created


def horizon_end() -> date:
    return today_local() + timedelta(days=settings.ORDER_HORIZON_DAYS)


# ------------------------------------------------------------------ output

def subscription_out(sub: TiffinSubscription) -> dict:
    plan, provider = sub.plan, sub.plan.provider
    today = today_local()
    return {
        "id": sub.id, "user_id": sub.user_id, "plan_id": plan.id, "plan_name": plan.name, "provider_id": provider.id,
        "provider_name": provider.business_name, "flat_id": sub.flat_id, "status": sub.status, "diet": sub.diet, "spice_level": sub.spice_level,
        "allergies": sub.allergies or [], "meals": sub.meals, "days_per_week": sub.days_per_week, "start_date": sub.start_date,
        "trial_ends_on": sub.trial_ends_on, "delivery_address": sub.delivery_address, "building": sub.building, "locality": sub.locality,
        "delivery_notes": sub.delivery_notes, "paused_now": pause_covers(sub, today),
        "pauses": [{"id": p.id, "start_date": p.start_date, "end_date": p.end_date} for p in sub.pauses], "created_at": sub.created_at,
    }


def order_out(db: Session, order: MealOrder, refund_status: Optional[str] = None) -> dict:
    cutoff = order_cutoff(order)
    if refund_status is None:
        refund = db.query(RefundRequest.status).filter(RefundRequest.order_id == order.id).first()
        refund_status = refund[0] if refund else None
    return {
        "id": order.id, "subscription_id": order.subscription_id, "provider_id": order.provider_id, "service_date": order.service_date,
        "meal_type": order.meal_type, "status": order.status, "unit_price": float(order.unit_price), "quantity": order.quantity,
        "is_guest": order.is_guest, "is_trial": order.is_trial, "diet": order.diet, "spice_level": order.spice_level,
        "allergies": order.allergies or [], "menu_item": catalog_service.menu_out(order.menu_item) if order.menu_item else None,
        "cutoff_at": cutoff, "can_modify": order.status in MODIFIABLE_ORDER_STATUSES and cutoff > now_utc(),
        "delivered_at": order.delivered_at, "refund_status": refund_status,
    }


def get_subscription(db: Session, user: User, sub_id: int) -> TiffinSubscription:
    sub = db.get(TiffinSubscription, sub_id)
    if not sub or sub.user_id != user.id:
        raise NotFound("Subscription not found")
    return sub


def _locked(order: MealOrder) -> dict:
    return {"order_id": order.id, "service_date": order.service_date, "meal_type": order.meal_type, "cutoff_at": order_cutoff(order).isoformat()}


def _change_result(db: Session, sub: TiffinSubscription, applied: int, locked: list, verb: str) -> dict:
    message = f"{verb} applied to {applied} upcoming meal(s)."
    if locked:
        message += f" {len(locked)} meal(s) are past their cutoff and will still be delivered and billed."
    return {"applied_orders": applied, "locked_orders": locked, "message": message, "subscription": subscription_out(sub)}


# ------------------------------------------------------------------ subscriptions

def create_subscription(db: Session, user: User, data) -> TiffinSubscription:
    if user.role == "provider":
        raise Forbidden("Provider accounts cannot subscribe to tiffin plans")
    plan = db.get(TiffinPlan, data.plan_id)
    if not plan or not plan.is_active or not plan.provider.is_active:
        raise NotFound("Plan not found")
    if plan.is_high_protein and not premium_service.is_premium(db, user.id):
        from app.core.exceptions import PaymentRequired
        raise PaymentRequired("High-protein plans are available with Nestmate Premium")
    if data.diet.value not in plan.diet_types:
        raise BadRequest(f"This plan does not serve '{data.diet.value}' meals (available: {', '.join(plan.diet_types)})", code="diet_unavailable")
    meals = [m.value for m in data.meals]
    if not set(meals) <= set(plan.meals_offered):
        raise BadRequest(f"This plan only offers: {', '.join(plan.meals_offered)}", code="meal_unavailable")
    if data.days_per_week not in plan.days_options:
        raise BadRequest(f"This plan is available for {', '.join(map(str, plan.days_options))} days a week", code="days_unavailable")
    if data.start_date < today_local():
        raise BadRequest("start_date cannot be in the past", code="invalid_start_date")
    if data.start_date > today_local() + timedelta(days=60):
        raise BadRequest("start_date can be at most 60 days ahead", code="invalid_start_date")
    if data.flat_id is not None and not flat_service.active_member(db, data.flat_id, user.id):
        raise Forbidden("You are not an active member of this flat", code="not_flat_member")
    duplicate = db.query(TiffinSubscription.id).filter(TiffinSubscription.user_id == user.id, TiffinSubscription.plan_id == plan.id,
                                                       TiffinSubscription.status.in_(OPEN_STATUSES)).first()
    if duplicate:
        raise Conflict("You already have an active subscription to this plan", code="duplicate_subscription")

    sub = TiffinSubscription(
        user_id=user.id, plan_id=plan.id, flat_id=data.flat_id, status="trial" if data.start_with_trial else "active", diet=data.diet.value,
        spice_level=data.spice_level.value, allergies=data.allergies, meals=meals, days_per_week=data.days_per_week, start_date=data.start_date,
        trial_ends_on=data.start_date + timedelta(days=settings.TRIAL_DAYS - 1) if data.start_with_trial else None,
        activated_at=None if data.start_with_trial else now_utc(), delivery_address=data.delivery_address, building=data.building,
        locality=data.locality, latitude=data.latitude, longitude=data.longitude, delivery_notes=data.delivery_notes,
    )
    db.add(sub)
    db.flush()
    generate_orders(db, sub, data.start_date, max(horizon_end(), data.start_date + timedelta(days=settings.ORDER_HORIZON_DAYS)))
    notification_service.notify(db, plan.provider.user_id, "new_subscription", "New tiffin subscriber",
                                f"{user.full_name} subscribed to '{plan.name}' starting {data.start_date:%d %b}.", {"subscription_id": sub.id})
    db.commit()
    return sub


def update_subscription(db: Session, user: User, sub_id: int, data) -> TiffinSubscription:
    sub = get_subscription(db, user, sub_id)
    if sub.status not in OPEN_STATUSES:
        raise Conflict("This subscription is no longer active", code="invalid_state")
    values = data.model_dump(exclude_unset=True, mode="json")
    if "allergies" in values and values["allergies"] is not None:
        values["allergies"] = list(dict.fromkeys(a.strip().lower() for a in values["allergies"] if a.strip()))
    for key, value in values.items():
        if value is not None or key in ("building", "locality", "delivery_notes"):
            setattr(sub, key, value)
    # propagate to meals that can still change
    for order in db.query(MealOrder).filter(MealOrder.subscription_id == sub.id, MealOrder.is_guest.is_(False), MealOrder.service_date >= today_local(),
                                            MealOrder.status.in_(["scheduled", "paused"])).all():
        if not cutoff_passed(order):
            order.spice_level, order.allergies = sub.spice_level, list(sub.allergies or [])
            if order.menu_item and _allergen_conflict(order.menu_item, order.allergies):
                order.menu_item_id = None
    sync_menu_to_orders(db, sub.plan.provider_id, {o.service_date for o in sub.orders if o.menu_item_id is None})
    db.commit()
    return sub


def activate_subscription(db: Session, user: User, sub_id: int) -> TiffinSubscription:
    sub = get_subscription(db, user, sub_id)
    if sub.status != "trial":
        raise Conflict("Only a trial can be converted to a monthly subscription", code="invalid_state")
    if sub.trial_ends_on and today_local() > sub.trial_ends_on + timedelta(days=1):
        raise Conflict("The trial has ended. Please start a new subscription.", code="trial_expired")
    sub.status, sub.activated_at = "active", now_utc()
    refresh_status(sub)
    generate_orders(db, sub, max(today_local(), sub.start_date), horizon_end())
    db.commit()
    return sub


def cancel_subscription(db: Session, user: User, sub_id: int) -> dict:
    sub = get_subscription(db, user, sub_id)
    if sub.status not in OPEN_STATUSES:
        raise Conflict("This subscription is already closed", code="invalid_state")
    applied, locked = 0, []
    for order in db.query(MealOrder).filter(MealOrder.subscription_id == sub.id, MealOrder.service_date >= today_local(),
                                            MealOrder.status.in_(["scheduled", "paused"])).all():
        if cutoff_passed(order) and order.status == "scheduled":
            locked.append(_locked(order))
        else:
            order.status = "cancelled"
            applied += 1
    sub.status, sub.cancelled_at = "cancelled", now_utc()
    notification_service.notify(db, sub.plan.provider.user_id, "subscription_cancelled", "Subscription cancelled",
                                f"{user.full_name} cancelled '{sub.plan.name}'.", {"subscription_id": sub.id})
    db.commit()
    return _change_result(db, sub, applied, locked, "Cancellation")


def pause_subscription(db: Session, user: User, sub_id: int, start: date, end: Optional[date]) -> dict:
    sub = get_subscription(db, user, sub_id)
    if sub.status not in ("active", "paused"):
        raise Conflict("Only an active (non-trial) subscription can be paused", code="invalid_state")
    if start < today_local():
        raise BadRequest("Pause cannot start in the past", code="invalid_date")
    for pause in sub.pauses:
        if start <= (pause.end_date or date.max) and pause.start_date <= (end or date.max):
            raise Conflict("This overlaps an existing pause", code="pause_overlap")
    sub.pauses.append(SubscriptionPause(start_date=start, end_date=end))
    query = db.query(MealOrder).filter(MealOrder.subscription_id == sub.id, MealOrder.is_guest.is_(False), MealOrder.service_date >= start,
                                       MealOrder.status == "scheduled")
    if end:
        query = query.filter(MealOrder.service_date <= end)
    applied, locked = 0, []
    for order in query.all():
        if cutoff_passed(order):
            locked.append(_locked(order))
        else:
            order.status = "paused"
            applied += 1
    refresh_status(sub)
    db.commit()
    return _change_result(db, sub, applied, locked, "Pause")


def resume_subscription(db: Session, user: User, sub_id: int, resume_from: Optional[date]) -> dict:
    sub = get_subscription(db, user, sub_id)
    if sub.status not in ("active", "paused"):
        raise Conflict("Subscription is not active", code="invalid_state")
    resume_from = resume_from or today_local()
    if resume_from < today_local():
        raise BadRequest("Resume date cannot be in the past", code="invalid_date")
    touched = False
    for pause in list(sub.pauses):
        if pause.end_date is not None and pause.end_date < resume_from:
            continue
        if pause.start_date >= resume_from:
            sub.pauses.remove(pause)
        else:
            pause.end_date, pause.ended_early_at = resume_from - timedelta(days=1), now_utc()
        touched = True
    if not touched:
        raise Conflict("There is no pause to end from that date", code="not_paused")
    applied, locked = 0, []
    for order in db.query(MealOrder).filter(MealOrder.subscription_id == sub.id, MealOrder.service_date >= resume_from,
                                            MealOrder.status == "paused", MealOrder.is_guest.is_(False)).all():
        if pause_covers(sub, order.service_date):
            continue
        if cutoff_passed(order):
            locked.append(_locked(order))
        else:
            order.status = "scheduled"
            applied += 1
    db.flush()
    generate_orders(db, sub, resume_from, horizon_end())
    refresh_status(sub)
    db.commit()
    return _change_result(db, sub, applied, locked, "Resume")


def list_subscriptions(db: Session, user: User, include_closed: bool) -> list[TiffinSubscription]:
    query = db.query(TiffinSubscription).filter(TiffinSubscription.user_id == user.id)
    if not include_closed:
        query = query.filter(TiffinSubscription.status.in_(OPEN_STATUSES))
    return query.order_by(TiffinSubscription.id.desc()).all()


# ------------------------------------------------------------------ orders

def list_orders(db: Session, user: User, *, subscription_id: Optional[int], start: Optional[date], end: Optional[date],
                status: Optional[str], limit: int, offset: int) -> dict:
    start = start or today_local()
    end = end or start + timedelta(days=settings.ORDER_HORIZON_DAYS)
    query = db.query(MealOrder).filter(MealOrder.user_id == user.id, MealOrder.service_date.between(start, end))
    if subscription_id:
        get_subscription(db, user, subscription_id)
        query = query.filter(MealOrder.subscription_id == subscription_id)
    if status:
        query = query.filter(MealOrder.status == status)
    total = query.count()
    orders = query.order_by(MealOrder.service_date, MealOrder.meal_type, MealOrder.id).offset(offset).limit(limit).all()
    refunds = {oid: st for oid, st in db.query(RefundRequest.order_id, RefundRequest.status).filter(RefundRequest.order_id.in_([o.id for o in orders])).all()} if orders else {}
    return {"items": [order_out(db, o, refunds.get(o.id)) for o in orders], "total": total, "limit": limit, "offset": offset}


def get_order(db: Session, user: User, order_id: int) -> MealOrder:
    order = db.get(MealOrder, order_id)
    if not order or order.user_id != user.id:
        raise NotFound("Order not found")
    return order


def skip_order(db: Session, user: User, order_id: int, skip: bool) -> MealOrder:
    order = get_order(db, user, order_id)
    if skip:
        if order.status != "scheduled":
            raise Conflict(f"This meal is {order.status} and cannot be skipped", code="invalid_state")
        ensure_before_cutoff(order, "skip")
        order.status = "cancelled" if order.is_guest else "skipped"
    else:
        if order.status != "skipped":
            raise Conflict("Only skipped meals can be restored", code="invalid_state")
        ensure_before_cutoff(order, "change")
        if pause_covers(order.subscription, order.service_date):
            raise Conflict("This day falls inside a pause. Resume the subscription first.", code="paused")
        order.status = "scheduled"
    db.commit()
    return order


def swap_order(db: Session, user: User, order_id: int, menu_item_id: int) -> MealOrder:
    order = get_order(db, user, order_id)
    if order.status != "scheduled":
        raise Conflict(f"This meal is {order.status} and cannot be swapped", code="invalid_state")
    ensure_before_cutoff(order, "swap")
    item = db.get(MenuItem, menu_item_id)
    if not item or item.provider_id != order.provider_id or item.menu_date != order.service_date or item.meal_type != order.meal_type:
        raise BadRequest("That dish is not on this provider's menu for the same day and meal", code="invalid_menu_item")
    if item.diet_type != order.diet:
        raise BadRequest(f"That dish is '{item.diet_type}', but this order is '{order.diet}'", code="diet_mismatch")
    if (item.is_festival or item.is_fasting) and not premium_service.is_premium(db, user.id):
        from app.core.exceptions import PaymentRequired
        raise PaymentRequired("Festival and fasting-day menus are available with Nestmate Premium")
    if _allergen_conflict(item, order.allergies):
        raise BadRequest("That dish contains an allergen you listed", code="allergen_conflict")
    order.menu_item_id = item.id
    db.commit()
    return order


def alternatives_for(db: Session, user: User, order_id: int) -> list[dict]:
    order = get_order(db, user, order_id)
    premium = premium_service.is_premium(db, user.id)
    items = db.query(MenuItem).filter(MenuItem.provider_id == order.provider_id, MenuItem.menu_date == order.service_date,
                                      MenuItem.meal_type == order.meal_type, MenuItem.diet_type == order.diet).all()
    return [catalog_service.menu_out(i) for i in items
            if (premium or not (i.is_festival or i.is_fasting)) and not _allergen_conflict(i, order.allergies)]


def add_guest_meal(db: Session, user: User, data) -> MealOrder:
    sub = get_subscription(db, user, data.subscription_id)
    if sub.status not in ("active", "paused", "trial"):
        raise Conflict("Subscription is not active", code="invalid_state")
    plan = sub.plan
    if data.meal_type.value not in plan.meals_offered:
        raise BadRequest(f"This plan only offers: {', '.join(plan.meals_offered)}", code="meal_unavailable")
    if data.diet.value not in plan.diet_types:
        raise BadRequest("This plan does not serve that diet", code="diet_unavailable")
    if data.service_date < today_local() or data.service_date > today_local() + timedelta(days=settings.ORDER_HORIZON_DAYS):
        raise BadRequest(f"Guest meals can be booked up to {settings.ORDER_HORIZON_DAYS} days ahead", code="invalid_date")
    if cutoff_datetime(data.service_date, data.meal_type.value, plan.cutoff_hours) <= now_utc():
        raise Conflict("The cutoff for that meal has passed, so a guest meal cannot be added.", code="cutoff_passed")
    item = pick_menu_item(db, plan.provider_id, data.service_date, data.meal_type.value, data.diet.value, [], False)
    order = MealOrder(subscription_id=sub.id, user_id=user.id, provider_id=plan.provider_id, plan_id=plan.id, service_date=data.service_date,
                      meal_type=data.meal_type.value, menu_item_id=item.id if item else None, status="scheduled",
                      unit_price=plan.guest_meal_price, quantity=data.quantity, is_guest=True, diet=data.diet.value,
                      spice_level=sub.spice_level, allergies=[])
    db.add(order)
    db.commit()
    return order


def tracking(db: Session, user: User, order_id: int) -> dict:
    order = get_order(db, user, order_id)
    return {"order_id": order.id, "status": order.status, "service_date": order.service_date, "meal_type": order.meal_type,
            "scheduled_for": meal_datetime(order.service_date, order.meal_type), "delivered_at": order.delivered_at,
            "events": [{"status": e.status, "note": e.note, "created_at": e.created_at} for e in order.events]}


# ------------------------------------------------------------------ refunds

def refund_out(db: Session, refund: RefundRequest) -> dict:
    order = refund.order
    return {"id": refund.id, "order_id": refund.order_id, "user_id": refund.user_id, "provider_id": refund.provider_id, "reason": refund.reason,
            "amount": float(refund.amount), "status": refund.status, "resolution_note": refund.resolution_note, "created_at": refund.created_at,
            "resolved_at": refund.resolved_at, "service_date": order.service_date, "meal_type": order.meal_type}


def request_refund(db: Session, user: User, order_id: int, reason: str) -> RefundRequest:
    order = get_order(db, user, order_id)
    if order.status in ("skipped", "paused", "cancelled", "refunded"):
        raise Conflict(f"A {order.status} meal cannot be refunded", code="invalid_state")
    if meal_datetime(order.service_date, order.meal_type) > now_utc():
        raise Conflict("You can request a refund once the meal time has passed", code="too_early")
    if (today_local() - order.service_date).days > 3:
        raise Conflict("Refund requests must be raised within 3 days of the meal", code="window_closed")
    if db.query(RefundRequest.id).filter(RefundRequest.order_id == order.id).first():
        raise Conflict("A refund has already been requested for this meal", code="duplicate_refund")
    refund = RefundRequest(order_id=order.id, user_id=user.id, provider_id=order.provider_id, reason=reason,
                           amount=float(order.unit_price) * order.quantity)
    db.add(refund)
    db.flush()
    provider = db.get(TiffinProvider, order.provider_id)
    notification_service.notify(db, provider.user_id, "refund_request", "Refund requested",
                                f"{user.full_name} reported that the {order.meal_type} of {order.service_date:%d %b} did not arrive.",
                                {"refund_id": refund.id, "order_id": order.id})
    db.commit()
    return refund


def list_refunds(db: Session, user: User) -> list[RefundRequest]:
    return db.query(RefundRequest).filter(RefundRequest.user_id == user.id).order_by(RefundRequest.id.desc()).all()


# ------------------------------------------------------------------ flat plans

def flat_tiffin_summary(db: Session, user: User, flat_id: int) -> dict:
    from app.services import billing_service
    flat = flat_service.get_flat_for_member(db, flat_id, user)
    today = today_local()
    members, groups = [], {}
    for member in flat.members:
        if member.status != "active":
            continue
        sub = (db.query(TiffinSubscription).filter(TiffinSubscription.user_id == member.user_id, TiffinSubscription.flat_id == flat_id,
                                                   TiffinSubscription.status.in_(OPEN_STATUSES)).order_by(TiffinSubscription.id.desc()).first())
        row = {"user_id": member.user_id, "full_name": member.user.full_name, "subscribed": sub is not None}
        if sub:
            estimate = billing_service.estimate_month(db, sub, today.year, today.month)
            row.update(subscription_id=sub.id, plan_id=sub.plan_id, plan_name=sub.plan.name, diet=sub.diet, meals=sub.meals, status=sub.status,
                       estimated_monthly_cost=estimate["total"])
            groups.setdefault(sub.plan.provider_id, []).append(sub)
        else:
            row.update(estimated_monthly_cost=0.0)  # flatmates who do not subscribe are never charged
        members.append(row)
    discounts = []
    for provider_id, subs in groups.items():
        plan = subs[0].plan
        subscribers = sum(1 for s in subs if s.status in ("active", "paused"))
        discounts.append({"provider_id": provider_id, "provider_name": plan.provider.business_name, "subscribers": subscribers,
                          "required": plan.group_min_subscribers, "discount_pct": plan.group_discount_pct if subscribers >= plan.group_min_subscribers else 0,
                          "discount_active": subscribers >= plan.group_min_subscribers and plan.group_discount_pct > 0})
    return {"flat_id": flat_id, "members": members, "group_discounts": discounts,
            "note": "Each flatmate is billed only for their own meals; flatmates without a subscription are not charged."}


def invite_flat_to_plan(db: Session, user: User, flat_id: int, plan_id: int) -> int:
    flat = flat_service.get_flat_for_member(db, flat_id, user)
    plan = db.get(TiffinPlan, plan_id)
    if not plan or not plan.is_active:
        raise NotFound("Plan not found")
    count = 0
    for member in flat.members:
        if member.status == "active" and member.user_id != user.id:
            notification_service.notify(db, member.user_id, "tiffin_invite", "Tiffin plan suggestion",
                                        f"{user.full_name} suggests '{plan.name}' by {plan.provider.business_name}. Join with your own diet and pay only for your meals.",
                                        {"flat_id": flat_id, "plan_id": plan_id})
            count += 1
    db.commit()
    return count
