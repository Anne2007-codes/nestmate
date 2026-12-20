"""Premium membership: status, activation and profile boosts."""
from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import Conflict, NotFound
from app.core.timeutils import now_utc
from app.models import PremiumSubscription, Profile


def active_subscription(db: Session, user_id: int):
    return (
        db.query(PremiumSubscription)
        .filter(PremiumSubscription.user_id == user_id, PremiumSubscription.expires_at > now_utc())
        .order_by(PremiumSubscription.expires_at.desc()).first()
    )


def is_premium(db: Session, user_id: int) -> bool:
    return active_subscription(db, user_id) is not None


def activate(db: Session, user_id: int, payment_id: int | None) -> PremiumSubscription:
    """Start or extend premium. Called once a premium payment succeeds (no commit)."""
    current = active_subscription(db, user_id)
    start = current.expires_at if current else now_utc()
    sub = PremiumSubscription(user_id=user_id, payment_id=payment_id, starts_at=start,
                              expires_at=start + timedelta(days=settings.PREMIUM_DURATION_DAYS))
    db.add(sub)
    db.flush()
    return sub


def status(db: Session, user_id: int) -> dict:
    sub = active_subscription(db, user_id)
    profile = db.query(Profile).filter(Profile.user_id == user_id).first()
    boosted = bool(profile and profile.boosted_until and profile.boosted_until > now_utc())
    return {
        "is_premium": sub is not None,
        "expires_at": sub.expires_at if sub else None,
        "price": settings.PREMIUM_PRICE_MONTHLY,
        "currency": settings.CURRENCY,
        "duration_days": settings.PREMIUM_DURATION_DAYS,
        "boost_active": boosted,
        "boosted_until": profile.boosted_until if boosted else None,
        "benefits": ["unlimited_swipes", "who_liked_me", "profile_boost", "high_protein_plans", "festival_and_fasting_menus"],
    }


def boost_profile(db: Session, user_id: int) -> Profile:
    profile = db.query(Profile).filter(Profile.user_id == user_id).first()
    if not profile:
        raise NotFound("Create your profile before boosting", code="profile_missing")
    if profile.boosted_until and profile.boosted_until > now_utc():
        raise Conflict("Your profile is already boosted", code="already_boosted")
    profile.boosted_until = now_utc() + timedelta(hours=settings.BOOST_HOURS)
    db.commit()
    return profile
