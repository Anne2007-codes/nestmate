"""Tiffin providers, plans, menus, provider suggestions and provider reviews."""
from datetime import date, timedelta
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequest, Conflict, Forbidden, NotFound
from app.core.money import money
from app.core.timeutils import now_utc, today_local
from app.models import (
    MealOrder, MenuItem, Profile, ProviderReview, TiffinPlan, TiffinProvider, TiffinSubscription, User,
)
from app.services import listing_service, notification_service, premium_service


# ------------------------------------------------------------------ providers

def provider_out(provider: TiffinProvider, private: bool = False) -> dict:
    data = {
        "id": provider.id, "business_name": provider.business_name, "description": provider.description, "address": provider.address,
        "city": provider.city, "latitude": provider.latitude, "longitude": provider.longitude, "service_areas": provider.service_areas or [],
        "delivery_radius_km": provider.delivery_radius_km, "fssai_verified": provider.fssai_status == "verified",
        "hygiene_badge": provider.hygiene_badge, "rating_avg": round(provider.rating_avg or 0, 2), "rating_count": provider.rating_count,
        "is_active": provider.is_active,
    }
    if private:
        data.update(fssai_license_number=provider.fssai_license_number, fssai_status=provider.fssai_status)
    elif provider.fssai_status == "verified":
        data["fssai_license_number"] = provider.fssai_license_number
    return data


def upsert_provider(db: Session, user: User, data) -> TiffinProvider:
    if user.role != "provider":
        raise Forbidden("Only provider accounts can create a provider profile")
    provider = db.query(TiffinProvider).filter(TiffinProvider.user_id == user.id).first()
    values = data.model_dump()
    if provider is None:
        provider = TiffinProvider(user_id=user.id, fssai_status="pending")
        db.add(provider)
    licence_changed = provider.fssai_license_number != values["fssai_license_number"]
    for key, value in values.items():
        setattr(provider, key, value)
    if licence_changed:
        provider.fssai_status, provider.fssai_verified_at = "pending", None
    db.commit()
    return provider


def get_provider(db: Session, provider_id: int, active_only: bool = True) -> TiffinProvider:
    provider = db.get(TiffinProvider, provider_id)
    if not provider or (active_only and not provider.is_active):
        raise NotFound("Provider not found")
    return provider


def search_providers(db: Session, *, city: Optional[str], area: Optional[str], diet: Optional[str], fssai_verified: Optional[bool],
                     min_rating: Optional[float], limit: int, offset: int) -> dict:
    query = db.query(TiffinProvider).join(User, User.id == TiffinProvider.user_id).filter(TiffinProvider.is_active.is_(True), User.is_active.is_(True))
    if city:
        query = query.filter(func.lower(TiffinProvider.city) == city.lower())
    if fssai_verified:
        query = query.filter(TiffinProvider.fssai_status == "verified")
    if min_rating is not None:
        query = query.filter(TiffinProvider.rating_avg >= min_rating)
    providers = query.order_by(TiffinProvider.rating_avg.desc(), TiffinProvider.id).all()
    if area:
        needle = area.lower()
        providers = [p for p in providers if any(needle in a.lower() for a in (p.service_areas or []))]
    if diet:
        providers = [p for p in providers if any(diet in pl.diet_types for pl in p.plans if pl.is_active)]
    total = len(providers)
    return {"items": [provider_out(p) for p in providers[offset: offset + limit]], "total": total, "limit": limit, "offset": offset}


def _serves_location(provider: TiffinProvider, locality: Optional[str], lat: Optional[float], lng: Optional[float]) -> bool:
    if locality and any(locality.lower() in a.lower() or a.lower() in locality.lower() for a in (provider.service_areas or [])):
        return True
    if lat is not None and lng is not None and provider.latitude is not None and provider.delivery_radius_km:
        return listing_service.haversine_km(lat, lng, provider.latitude, provider.longitude) <= provider.delivery_radius_km
    return False


def suggest_providers(db: Session, user: User, *, diet: Optional[str], meal_type: Optional[str], locality: Optional[str],
                      lat: Optional[float], lng: Optional[float], city: Optional[str], limit: int) -> list[dict]:
    profile = db.query(Profile).filter(Profile.user_id == user.id).first()
    diet = diet or (profile.food_habit if profile else None)
    city = city or (profile.city if profile else None)
    if not diet:
        raise BadRequest("Provide diet or complete your profile so food habits are known", code="diet_missing")
    if not city:
        raise BadRequest("Provide city or complete your profile", code="city_missing")
    locality = locality or (profile.area if profile else None)
    providers = (db.query(TiffinProvider).join(User, User.id == TiffinProvider.user_id)
                 .filter(func.lower(TiffinProvider.city) == city.lower(), TiffinProvider.is_active.is_(True), User.is_active.is_(True)).all())
    premium = premium_service.is_premium(db, user.id)
    ranked = []
    for provider in providers:
        plans = [p for p in provider.plans if p.is_active and diet in p.diet_types and (meal_type is None or meal_type in p.meals_offered)
                 and (premium or not p.is_high_protein)]
        if not plans:
            continue
        serves = _serves_location(provider, locality, lat, lng)
        if (locality or lat is not None) and not serves:
            continue
        score = (provider.rating_avg or 0) * 2 + (2 if provider.fssai_status == "verified" else 0) + (1 if provider.hygiene_badge else 0) + (3 if serves else 0)
        cheapest = min(float(p.price_per_meal) for p in plans)
        ranked.append((score, -cheapest, provider, plans, serves))
    ranked.sort(key=lambda r: (r[0], r[1]), reverse=True)
    return [{"provider": provider_out(p), "serves_your_area": serves, "match_score": round(score, 1),
             "plans": [plan_out(pl, p) for pl in plans]} for score, _, p, plans, serves in ranked[:limit]]


# ------------------------------------------------------------------ plans

def plan_out(plan: TiffinPlan, provider: Optional[TiffinProvider] = None) -> dict:
    provider = provider or plan.provider
    return {
        "id": plan.id, "provider_id": plan.provider_id, "provider_name": provider.business_name, "name": plan.name, "description": plan.description,
        "diet_types": plan.diet_types, "meals_offered": plan.meals_offered, "days_options": plan.days_options,
        "price_per_meal": float(plan.price_per_meal),
        "trial_price_per_meal": float(plan.trial_price_per_meal) if plan.trial_price_per_meal is not None else None,
        "guest_meal_price": float(plan.guest_meal_price), "group_discount_pct": plan.group_discount_pct,
        "group_min_subscribers": plan.group_min_subscribers, "cutoff_hours": plan.cutoff_hours,
        "is_high_protein": plan.is_high_protein, "is_active": plan.is_active,
        "monthly_estimate_one_meal_per_day": float(money(plan.price_per_meal * 26)),
    }


def create_plan(db: Session, provider: TiffinProvider, data) -> TiffinPlan:
    values = data.model_dump(mode="json")
    plan = TiffinPlan(provider_id=provider.id, **values)
    db.add(plan)
    db.commit()
    return plan


def own_plan(db: Session, provider: TiffinProvider, plan_id: int) -> TiffinPlan:
    plan = db.get(TiffinPlan, plan_id)
    if not plan or plan.provider_id != provider.id:
        raise NotFound("Plan not found")
    return plan


def update_plan(db: Session, provider: TiffinProvider, plan_id: int, data) -> TiffinPlan:
    plan = own_plan(db, provider, plan_id)
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(plan, key, value)
    db.commit()
    return plan


def list_plans(db: Session, *, provider_id: Optional[int], diet: Optional[str], meal_type: Optional[str], high_protein: Optional[bool],
               city: Optional[str], viewer: Optional[User]) -> list[dict]:
    query = (db.query(TiffinPlan).join(TiffinProvider, TiffinProvider.id == TiffinPlan.provider_id)
             .filter(TiffinPlan.is_active.is_(True), TiffinProvider.is_active.is_(True)))
    if provider_id:
        query = query.filter(TiffinPlan.provider_id == provider_id)
    if city:
        query = query.filter(func.lower(TiffinProvider.city) == city.lower())
    if high_protein is not None:
        query = query.filter(TiffinPlan.is_high_protein.is_(high_protein))
    plans = query.order_by(TiffinPlan.price_per_meal).all()
    if diet:
        plans = [p for p in plans if diet in p.diet_types]
    if meal_type:
        plans = [p for p in plans if meal_type in p.meals_offered]
    return [plan_out(p) for p in plans]


# ------------------------------------------------------------------ menus

def menu_out(item: MenuItem) -> dict:
    return {c.name: getattr(item, c.name) for c in MenuItem.__table__.columns if c.name not in ("created_at", "updated_at")}


def bulk_upsert_menu(db: Session, provider: TiffinProvider, items) -> list[MenuItem]:
    saved = []
    for entry in items:
        if entry.is_festival and not entry.festival_name and not entry.is_fasting:
            raise BadRequest("festival_name is required for festival menu items", code="festival_name_required")
        existing = (db.query(MenuItem).filter(MenuItem.provider_id == provider.id, MenuItem.menu_date == entry.menu_date,
                                              MenuItem.meal_type == entry.meal_type.value, MenuItem.diet_type == entry.diet_type.value,
                                              MenuItem.title == entry.title).first())
        values = entry.model_dump(mode="json", exclude={"menu_date"})
        if existing:
            item = existing
            for key, value in values.items():
                setattr(item, key, value)
        else:
            item = MenuItem(provider_id=provider.id, menu_date=entry.menu_date, **values)
            db.add(item)
        saved.append(item)
    db.flush()
    dates = {i.menu_date for i in saved}
    from app.services import subscription_service
    subscription_service.sync_menu_to_orders(db, provider.id, dates)
    db.commit()
    return saved


def delete_menu_item(db: Session, provider: TiffinProvider, item_id: int) -> None:
    item = db.get(MenuItem, item_id)
    if not item or item.provider_id != provider.id:
        raise NotFound("Menu item not found")
    day = item.menu_date
    db.query(MealOrder).filter(MealOrder.menu_item_id == item.id).update({"menu_item_id": None})
    db.delete(item)
    db.flush()
    from app.services import subscription_service
    subscription_service.sync_menu_to_orders(db, provider.id, {day})
    db.commit()


def public_menu(db: Session, provider_id: int, start: date, end: date, diet: Optional[str], meal_type: Optional[str], viewer: Optional[User]) -> dict:
    get_provider(db, provider_id)
    if end < start or (end - start).days > 31:
        raise BadRequest("Choose a date range of at most 31 days", code="invalid_range")
    query = db.query(MenuItem).filter(MenuItem.provider_id == provider_id, MenuItem.menu_date.between(start, end))
    if diet:
        query = query.filter(MenuItem.diet_type == diet)
    if meal_type:
        query = query.filter(MenuItem.meal_type == meal_type)
    items = query.order_by(MenuItem.menu_date, MenuItem.meal_type, MenuItem.diet_type).all()
    premium = bool(viewer and premium_service.is_premium(db, viewer.id))
    visible = [i for i in items if premium or not (i.is_festival or i.is_fasting)]
    return {"items": [menu_out(i) for i in visible], "festival_items_locked": len(items) - len(visible)}


# ------------------------------------------------------------------ reviews

def review_provider(db: Session, user: User, provider_id: int, rating: int, comment: Optional[str]) -> ProviderReview:
    provider = get_provider(db, provider_id)
    delivered = db.query(MealOrder.id).filter(MealOrder.user_id == user.id, MealOrder.provider_id == provider_id, MealOrder.status == "delivered").first()
    if not delivered:
        raise Forbidden("You can review a provider after receiving at least one meal", code="no_delivered_meal")
    review = db.query(ProviderReview).filter(ProviderReview.provider_id == provider_id, ProviderReview.user_id == user.id).first()
    if review:
        review.rating, review.comment = rating, comment
    else:
        review = ProviderReview(provider_id=provider_id, user_id=user.id, rating=rating, comment=comment)
        db.add(review)
    db.flush()
    avg, count = db.query(func.avg(ProviderReview.rating), func.count(ProviderReview.id)).filter(ProviderReview.provider_id == provider_id).one()
    provider.rating_avg, provider.rating_count = round(float(avg), 2), count
    db.commit()
    return review


def list_provider_reviews(db: Session, provider_id: int, limit: int, offset: int) -> dict:
    get_provider(db, provider_id)
    base = db.query(ProviderReview, User).join(User, User.id == ProviderReview.user_id).filter(ProviderReview.provider_id == provider_id)
    total = base.count()
    rows = base.order_by(ProviderReview.id.desc()).offset(offset).limit(limit).all()
    items = [{"id": r.id, "reviewer_id": u.id, "reviewer_name": u.full_name, "rating": r.rating, "comment": r.comment, "created_at": r.created_at} for r, u in rows]
    provider = db.get(TiffinProvider, provider_id)
    return {"items": items, "total": total, "average_rating": provider.rating_avg if total else None}
