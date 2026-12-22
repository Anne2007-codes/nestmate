"""Room listings: CRUD, search, map markers, favourites and photos."""
import math
from typing import Optional

from fastapi import UploadFile
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import BadRequest, Conflict, Forbidden, NotFound
from app.models import Favorite, Listing, Media, TiffinProvider, User
from app.services import storage_service

EARTH_KM = 6371.0088


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi, dlmb = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_KM * math.asin(math.sqrt(a))


def _bbox(lat: float, lng: float, radius_km: float) -> tuple[float, float, float, float]:
    dlat = math.degrees(radius_km / EARTH_KM)
    dlng = math.degrees(radius_km / (EARTH_KM * max(math.cos(math.radians(lat)), 0.01)))
    return lat - dlat, lat + dlat, lng - dlng, lng + dlng


def get_listing(db: Session, listing_id: int) -> Listing:
    listing = db.get(Listing, listing_id)
    if not listing:
        raise NotFound("Listing not found")
    return listing


def _own(db: Session, listing_id: int, user: User) -> Listing:
    listing = get_listing(db, listing_id)
    if listing.owner_id != user.id and user.role != "admin":
        raise Forbidden("You can only change your own listings")
    return listing


def _validate_provider(db: Session, provider_id: Optional[int]) -> None:
    if provider_id is not None:
        provider = db.get(TiffinProvider, provider_id)
        if not provider or not provider.is_active:
            raise BadRequest("Tiffin provider not found", code="invalid_provider")


def listing_out(db: Session, listing: Listing, viewer_id: Optional[int] = None, distance: Optional[float] = None,
                favorites: Optional[set] = None) -> dict:
    owner = listing.owner
    data = {c.name: getattr(listing, c.name) for c in Listing.__table__.columns}
    for key in ("total_rent", "rent_per_person", "deposit"):
        data[key] = float(data[key] or 0)
    data.update(owner_name=owner.full_name, owner_verified=owner.is_verified,
                photos=storage_service.photos_for(db, "listing", listing.id), distance_km=None if distance is None else round(distance, 2))
    if favorites is None and viewer_id:
        favorites = {f for (f,) in db.query(Favorite.listing_id).filter(Favorite.user_id == viewer_id, Favorite.listing_id == listing.id).all()}
    data["is_favorite"] = bool(favorites and listing.id in favorites)
    return data


def create_listing(db: Session, user: User, data) -> Listing:
    _validate_provider(db, data.tiffin_provider_id)
    values = data.model_dump(mode="json")
    if values.get("available_from"):
        from datetime import date
        values["available_from"] = date.fromisoformat(values["available_from"])
    listing = Listing(owner_id=user.id, **values)
    db.add(listing)
    db.commit()
    return listing


def update_listing(db: Session, user: User, listing_id: int, data) -> Listing:
    listing = _own(db, listing_id, user)
    values = data.model_dump(mode="json", exclude_unset=True)
    if "tiffin_provider_id" in values:
        _validate_provider(db, values["tiffin_provider_id"])
    if "available_from" in values and values["available_from"]:
        from datetime import date
        values["available_from"] = date.fromisoformat(values["available_from"])
    for key, value in values.items():
        if key == "amenities" and value is not None:
            value = [a.strip().lower() for a in value if a.strip()][:30]
        setattr(listing, key, value)
    if (listing.latitude is None) != (listing.longitude is None):
        raise BadRequest("latitude and longitude must be provided together")
    if float(listing.rent_per_person) > float(listing.total_rent):
        raise BadRequest("rent_per_person cannot exceed total_rent")
    db.commit()
    return listing


def delete_listing(db: Session, user: User, listing_id: int) -> None:
    listing = _own(db, listing_id, user)
    for media in db.query(Media).filter(Media.entity_type == "listing", Media.entity_id == listing.id).all():
        storage_service.delete_media(db, media)
    db.delete(listing)
    db.commit()


def _search_query(db: Session, *, city, area, min_rent, max_rent, room_type, furnishing, tiffin_included, available_by,
                  gender_preference, owner_id=None, include_closed=False):
    query = db.query(Listing).join(User, User.id == Listing.owner_id).filter(User.is_active.is_(True))
    if not include_closed:
        query = query.filter(Listing.status == "active")
    if owner_id is not None:
        query = query.filter(Listing.owner_id == owner_id)
    if city:
        query = query.filter(func.lower(Listing.city) == city.lower())
    if area:
        query = query.filter(Listing.area.ilike(f"%{area}%"))
    if min_rent is not None:
        query = query.filter(Listing.rent_per_person >= min_rent)
    if max_rent is not None:
        query = query.filter(Listing.rent_per_person <= max_rent)
    if room_type:
        query = query.filter(Listing.room_type == room_type)
    if furnishing:
        query = query.filter(Listing.furnishing == furnishing)
    if tiffin_included is not None:
        query = query.filter(Listing.tiffin_included.is_(tiffin_included))
    if available_by:
        query = query.filter(or_(Listing.available_from.is_(None), Listing.available_from <= available_by))
    if gender_preference:
        query = query.filter(Listing.gender_preference.in_(["any", gender_preference]))
    return query


def search_listings(db: Session, viewer: Optional[User], *, lat=None, lng=None, radius_km=None, sort="newest", limit=20, offset=0, **filters) -> dict:
    if (lat is None) != (lng is None):
        raise BadRequest("lat and lng must be provided together")
    if radius_km is not None and lat is None:
        raise BadRequest("radius_km requires lat and lng")
    query = _search_query(db, **filters)
    favorites = None
    if viewer:
        favorites = {f for (f,) in db.query(Favorite.listing_id).filter(Favorite.user_id == viewer.id).all()}

    if lat is not None:
        if radius_km:
            min_lat, max_lat, min_lng, max_lng = _bbox(lat, lng, radius_km)
            query = query.filter(Listing.latitude.between(min_lat, max_lat), Listing.longitude.between(min_lng, max_lng))
        else:
            query = query.filter(Listing.latitude.isnot(None))
        rows = [(l, haversine_km(lat, lng, l.latitude, l.longitude)) for l in query.limit(2000).all() if l.latitude is not None]
        if radius_km:
            rows = [r for r in rows if r[1] <= radius_km]
        key = {"price_asc": lambda r: float(r[0].rent_per_person), "price_desc": lambda r: -float(r[0].rent_per_person)}.get(sort, lambda r: r[1])
        rows.sort(key=key)
        total, page = len(rows), rows[offset: offset + limit]
        items = [listing_out(db, l, favorites=favorites, distance=d) for l, d in page]
    else:
        total = query.count()
        order = {"price_asc": Listing.rent_per_person.asc(), "price_desc": Listing.rent_per_person.desc()}.get(sort, Listing.id.desc())
        items = [listing_out(db, l, favorites=favorites) for l in query.order_by(order).offset(offset).limit(limit).all()]
    return {"items": items, "total": total, "limit": limit, "offset": offset}


def map_markers(db: Session, *, min_lat: float, max_lat: float, min_lng: float, max_lng: float, limit: int, **filters) -> list[dict]:
    if min_lat > max_lat or min_lng > max_lng:
        raise BadRequest("Invalid bounding box")
    query = _search_query(db, **filters).filter(Listing.latitude.between(min_lat, max_lat), Listing.longitude.between(min_lng, max_lng))
    listings = query.order_by(Listing.id.desc()).limit(limit).all()
    markers = []
    for l in listings:
        photos = storage_service.photos_for(db, "listing", l.id)
        markers.append({"id": l.id, "title": l.title, "latitude": l.latitude, "longitude": l.longitude,
                        "rent_per_person": float(l.rent_per_person), "room_type": l.room_type, "tiffin_included": l.tiffin_included,
                        "thumbnail": photos[0]["url"] if photos else None})
    return markers


def add_favorite(db: Session, user: User, listing_id: int) -> None:
    listing = get_listing(db, listing_id)
    if listing.owner_id == user.id:
        raise BadRequest("You cannot shortlist your own listing")
    if db.query(Favorite.id).filter(Favorite.user_id == user.id, Favorite.listing_id == listing_id).first():
        return
    db.add(Favorite(user_id=user.id, listing_id=listing_id))
    db.commit()


def remove_favorite(db: Session, user: User, listing_id: int) -> None:
    db.query(Favorite).filter(Favorite.user_id == user.id, Favorite.listing_id == listing_id).delete()
    db.commit()


def list_favorites(db: Session, user: User, limit: int, offset: int) -> dict:
    base = db.query(Listing).join(Favorite, Favorite.listing_id == Listing.id).filter(Favorite.user_id == user.id)
    total = base.count()
    items = base.order_by(Favorite.id.desc()).offset(offset).limit(limit).all()
    favs = {l.id for l in items}
    return {"items": [listing_out(db, l, favorites=favs) for l in items], "total": total, "limit": limit, "offset": offset}


def add_photo(db: Session, user: User, listing_id: int, upload: UploadFile) -> dict:
    listing = _own(db, listing_id, user)
    count = db.query(Media).filter(Media.entity_type == "listing", Media.entity_id == listing.id).count()
    if count >= settings.MAX_LISTING_PHOTOS:
        raise Conflict(f"A listing can have up to {settings.MAX_LISTING_PHOTOS} photos", code="photo_limit")
    media = storage_service.save_upload(db, user.id, upload, "listing", listing.id)
    db.commit()
    return {"id": media.id, "url": storage_service.media_url(media)}


def delete_photo(db: Session, user: User, listing_id: int, media_id: int) -> None:
    listing = _own(db, listing_id, user)
    media = db.query(Media).filter(Media.id == media_id, Media.entity_type == "listing", Media.entity_id == listing.id).first()
    if not media:
        raise NotFound("Photo not found")
    storage_service.delete_media(db, media)
    db.commit()
