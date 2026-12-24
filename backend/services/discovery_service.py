"""Swipe discovery: candidate search, filters, swipes, mutual matches, 'who liked me', boost."""
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import BadRequest, Conflict, NotFound, PaymentRequired
from app.core.timeutils import LOCAL_TZ, now_local, now_utc
from app.models import Listing, Match, Profile, Swipe, User
from app.services import compatibility_service, notification_service, premium_service, profile_service, trust_service

SCAN_LIMIT = 1000


def _start_of_local_day() -> datetime:
    return now_local().replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def swipes_used_today(db: Session, user_id: int) -> int:
    return db.query(func.count(Swipe.id)).filter(Swipe.swiper_id == user_id, Swipe.created_at >= _start_of_local_day()).scalar()


def quota(db: Session, user_id: int) -> dict:
    premium = premium_service.is_premium(db, user_id)
    used = swipes_used_today(db, user_id)
    return {"unlimited": premium, "limit": None if premium else settings.FREE_DAILY_SWIPES, "used": used,
            "remaining": None if premium else max(0, settings.FREE_DAILY_SWIPES - used)}


def _rent_ok(listings: list[Listing], profile: Profile, min_rent, max_rent) -> bool:
    if min_rent is None and max_rent is None:
        return True
    lo, hi = (min_rent or 0), (max_rent if max_rent is not None else float("inf"))
    if listings:
        return any(lo <= float(l.rent_per_person) <= hi for l in listings)
    b_lo = float(profile.budget_min) if profile.budget_min is not None else 0
    b_hi = float(profile.budget_max) if profile.budget_max is not None else float("inf")
    return b_lo <= hi and lo <= b_hi


def discover(db: Session, user: User, *, mode: Optional[str], area: Optional[str], city: Optional[str], min_rent: Optional[float],
             max_rent: Optional[float], room_type: Optional[str], furnishing: Optional[str], tiffin_included: Optional[bool],
             min_score: Optional[int], limit: int, offset: int) -> dict:
    me = profile_service.get_profile(db, user.id)
    excluded = trust_service.blocked_user_ids(db, user.id)
    excluded.add(user.id)
    swiped = {t for (t,) in db.query(Swipe.target_id).filter(Swipe.swiper_id == user.id).all()}
    excluded |= swiped

    in_city = func.lower(Profile.city) == (city or me.city).lower()
    if settings.DEMO_MODE:  # sample profiles are visible from any city
        in_city = or_(in_city, User.email.like("%@demo.nestmate.test"))
    query = (db.query(Profile, User).join(User, User.id == Profile.user_id)
             .filter(Profile.is_discoverable.is_(True), User.is_active.is_(True), in_city))
    if excluded:
        query = query.filter(~Profile.user_id.in_(excluded))
    if mode:
        query = query.filter(Profile.room_status == mode)
    rows = query.order_by(Profile.id).limit(SCAN_LIMIT).all()

    owner_ids = [p.user_id for p, _ in rows if p.room_status == "has_room"]
    listings_by_owner: dict[int, list[Listing]] = {}
    if owner_ids:
        for l in db.query(Listing).filter(Listing.owner_id.in_(owner_ids), Listing.status == "active").order_by(Listing.id.desc()).all():
            listings_by_owner.setdefault(l.owner_id, []).append(l)
    stats = profile_service.review_stats(db, [u.id for _, u in rows])
    needs_listing = room_type is not None or furnishing is not None or tiffin_included is not None

    results = []
    now = now_utc()
    for profile, candidate in rows:
        compat = compatibility_service.compute(me, profile)
        if compat["excluded"]:
            continue
        if min_score is not None and compat["score"] < min_score:
            continue
        listings = listings_by_owner.get(profile.user_id, [])
        if needs_listing:
            listings = [l for l in listings
                        if (room_type is None or l.room_type == room_type)
                        and (furnishing is None or l.furnishing == furnishing)
                        and (tiffin_included is None or l.tiffin_included == tiffin_included)]
            if not listings:
                continue
        if area:
            needle = area.lower()
            if not ((profile.area or "").lower().find(needle) >= 0 or any((l.area or "").lower().find(needle) >= 0 for l in listings)):
                continue
        if not _rent_ok(listings, profile, min_rent, max_rent):
            continue
        boosted = bool(profile.boosted_until and profile.boosted_until > now)
        results.append((boosted, compat["score"], profile, candidate, listings[0] if listings else None))

    results.sort(key=lambda r: (r[0], r[1]), reverse=True)
    page = results[offset: offset + limit]
    cards = [profile_service.build_card(db, p, u, me, listing=l, stats=stats.get(u.id, (None, 0)), with_listing=False) for _, _, p, u, l in page]
    return {"items": cards, "total": len(results), "limit": limit, "offset": offset, "swipe_quota": quota(db, user.id)}


def swipe(db: Session, user: User, target_id: int, direction: str) -> dict:
    if target_id == user.id:
        raise BadRequest("You cannot swipe on yourself")
    me = profile_service.get_profile(db, user.id)
    target_user = db.get(User, target_id)
    target = db.query(Profile).filter(Profile.user_id == target_id).first()
    if not target_user or not target_user.is_active or not target:
        raise NotFound("Profile not found")
    if trust_service.is_blocked(db, user.id, target_id):
        raise NotFound("Profile not found")
    if db.query(Swipe.id).filter(Swipe.swiper_id == user.id, Swipe.target_id == target_id).first():
        raise Conflict("You have already swiped on this profile", code="already_swiped")
    q = quota(db, user.id)
    if not q["unlimited"] and q["remaining"] <= 0:
        raise PaymentRequired("You have used all of today's free swipes. Upgrade to Premium for unlimited swipes.", code="swipe_limit_reached", details=q)

    db.add(Swipe(swiper_id=user.id, target_id=target_id, direction=direction))
    match = None
    if direction == "like":
        reciprocal = db.query(Swipe).filter(Swipe.swiper_id == target_id, Swipe.target_id == user.id, Swipe.direction == "like").first()
        if reciprocal:
            a, b = sorted((user.id, target_id))
            match = db.query(Match).filter(Match.user_a_id == a, Match.user_b_id == b).first()
            if match is None:
                compat = compatibility_service.compute(me, target)
                match = Match(user_a_id=a, user_b_id=b, compatibility_score=compat["score"])
                db.add(match)
                db.flush()
                for uid, other in ((user.id, target_user), (target_id, user)):
                    notification_service.notify(db, uid, "match", "It's a match!", f"You and {other.full_name} liked each other. Say hello!",
                                                {"match_id": match.id, "user_id": other.id})
        else:
            notification_service.notify(db, target_id, "like", "Someone likes you", "Someone liked your profile. Keep swiping to find out who!", {})
    db.commit()
    return {"matched": match is not None, "match_id": match.id if match else None,
            "swipe_quota": quota(db, user.id)}


def who_liked_me(db: Session, user: User, limit: int, offset: int) -> dict:
    me = profile_service.get_profile(db, user.id)
    blocked = trust_service.blocked_user_ids(db, user.id)
    mine = {t for (t,) in db.query(Swipe.target_id).filter(Swipe.swiper_id == user.id).all()}
    ids = [s for (s,) in db.query(Swipe.swiper_id).filter(Swipe.target_id == user.id, Swipe.direction == "like").order_by(Swipe.id.desc()).all()
           if s not in blocked and s not in mine]
    total = len(ids)
    cards = []
    for uid in ids[offset: offset + limit]:
        profile = db.query(Profile).filter(Profile.user_id == uid).first()
        candidate = db.get(User, uid)
        if profile and candidate and candidate.is_active:
            cards.append(profile_service.build_card(db, profile, candidate, me))
    return {"items": cards, "total": total, "limit": limit, "offset": offset}