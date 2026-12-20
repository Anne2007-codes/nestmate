"""Profiles, photos, public cards and review statistics."""
from datetime import timedelta
from typing import Optional

from fastapi import UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import BadRequest, Conflict, NotFound
from app.core.timeutils import now_utc
from app.models import Listing, Media, Profile, TiffinPlan, User, UserReview
from app.services import compatibility_service, storage_service


def get_profile(db: Session, user_id: int) -> Profile:
    profile = db.query(Profile).filter(Profile.user_id == user_id).first()
    if not profile:
        raise NotFound("Profile not found", code="profile_missing")
    return profile


def upsert_profile(db: Session, user: User, data) -> Profile:
    values = data.model_dump(mode="json")
    if values.get("tiffin_plan_id"):
        plan = db.get(TiffinPlan, values["tiffin_plan_id"])
        if not plan or not plan.is_active:
            raise BadRequest("Selected tiffin plan does not exist", code="invalid_plan")
    profile = db.query(Profile).filter(Profile.user_id == user.id).first()
    if profile is None:
        profile = Profile(user_id=user.id)
        db.add(profile)
    for key, value in values.items():
        setattr(profile, key, value)
    if values.get("move_in_date"):
        from datetime import date
        profile.move_in_date = date.fromisoformat(values["move_in_date"])
    db.commit()
    return profile


def profile_out(db: Session, profile: Profile) -> dict:
    return {**{c.name: getattr(profile, c.name) for c in Profile.__table__.columns},
            "photos": storage_service.photos_for(db, "profile", profile.id)}


def add_photo(db: Session, user: User, upload: UploadFile) -> dict:
    profile = get_profile(db, user.id)
    count = db.query(Media).filter(Media.entity_type == "profile", Media.entity_id == profile.id).count()
    if count >= settings.MAX_PROFILE_PHOTOS:
        raise Conflict(f"You can upload up to {settings.MAX_PROFILE_PHOTOS} photos", code="photo_limit")
    media = storage_service.save_upload(db, user.id, upload, "profile", profile.id)
    db.commit()
    return {"id": media.id, "url": storage_service.media_url(media)}


def delete_photo(db: Session, user: User, media_id: int) -> None:
    media = db.query(Media).filter(Media.id == media_id, Media.owner_id == user.id, Media.entity_type == "profile").first()
    if not media:
        raise NotFound("Photo not found")
    storage_service.delete_media(db, media)
    db.commit()


def review_stats(db: Session, user_ids: list[int]) -> dict[int, tuple[float, int]]:
    if not user_ids:
        return {}
    rows = (
        db.query(UserReview.reviewee_id, func.avg(UserReview.rating), func.count(UserReview.id))
        .filter(UserReview.reviewee_id.in_(user_ids)).group_by(UserReview.reviewee_id).all()
    )
    return {uid: (round(float(avg), 2), cnt) for uid, avg, cnt in rows}


def build_card(db: Session, profile: Profile, user: User, viewer_profile: Optional[Profile],
               listing: Optional[Listing] = None, stats: Optional[tuple] = None, with_listing: bool = True) -> dict:
    if with_listing and listing is None and profile.room_status == "has_room":
        listing = (db.query(Listing).filter(Listing.owner_id == user.id, Listing.status == "active").order_by(Listing.id.desc()).first())
    if stats is None:
        stats = review_stats(db, [user.id]).get(user.id, (None, 0))
    compat = compatibility_service.compute(viewer_profile, profile) if viewer_profile else None
    return {
        "user_id": user.id, "full_name": user.full_name, "age": profile.age, "gender": profile.gender,
        "city": profile.city, "area": profile.area, "occupation": profile.occupation, "bio": profile.bio,
        "room_status": profile.room_status,
        "budget_min": float(profile.budget_min) if profile.budget_min is not None else None,
        "budget_max": float(profile.budget_max) if profile.budget_max is not None else None,
        "move_in_date": profile.move_in_date,
        "tags": {k: getattr(profile, k) for k in ("sleep_schedule", "cleanliness", "smoking", "drinking", "pets", "food_habit", "guests", "work_mode")},
        "dealbreakers": profile.dealbreakers or [], "tiffin_interest": profile.tiffin_interest,
        "is_verified": user.is_verified, "rating_avg": stats[0], "rating_count": stats[1],
        "photos": storage_service.photos_for(db, "profile", profile.id),
        "listing": None if listing is None else {
            "id": listing.id, "title": listing.title, "area": listing.area, "rent_per_person": float(listing.rent_per_person),
            "room_type": listing.room_type, "furnishing": listing.furnishing, "tiffin_included": listing.tiffin_included},
        "compatibility": compat,
        "is_boosted": bool(profile.boosted_until and profile.boosted_until > now_utc()),
    }
