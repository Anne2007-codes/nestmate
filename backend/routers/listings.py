from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, get_optional_user
from app.models import User
from app.models.enums import Furnishing, RoomType
from app.schemas.common import Message
from app.schemas.listing import ListingIn, ListingOut, ListingPage, ListingUpdate, MapMarker
from app.schemas.profile import Photo
from app.services import listing_service

router = APIRouter(prefix="/listings", tags=["Room listings"])


def _filters(city: Optional[str] = None, area: Optional[str] = None, min_rent: Optional[float] = Query(None, ge=0), max_rent: Optional[float] = Query(None, ge=0),
             room_type: Optional[RoomType] = None, furnishing: Optional[Furnishing] = None,
             tiffin_included: Optional[bool] = Query(None, description="'Tiffin included' filter"), available_by: Optional[date] = None,
             gender_preference: Optional[str] = Query(None, pattern="^(male|female|non_binary|other)$")):
    return dict(city=city, area=area, min_rent=min_rent, max_rent=max_rent, room_type=room_type.value if room_type else None,
                furnishing=furnishing.value if furnishing else None, tiffin_included=tiffin_included, available_by=available_by,
                gender_preference=gender_preference)


@router.post("", response_model=ListingOut, status_code=201, summary="Post a room")
def create(body: ListingIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return listing_service.listing_out(db, listing_service.create_listing(db, user, body), user.id)


@router.get("", response_model=ListingPage, summary="Search rooms, optionally around a point (lat/lng/radius_km)")
def search(filters: dict = Depends(_filters), lat: Optional[float] = Query(None, ge=-90, le=90), lng: Optional[float] = Query(None, ge=-180, le=180),
           radius_km: Optional[float] = Query(None, gt=0, le=100), sort: str = Query("newest", pattern="^(newest|price_asc|price_desc|distance)$"),
           limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0), user: Optional[User] = Depends(get_optional_user), db: Session = Depends(get_db)):
    return listing_service.search_listings(db, user, lat=lat, lng=lng, radius_km=radius_km, sort=sort, limit=limit, offset=offset, **filters)


@router.get("/map", response_model=List[MapMarker], summary="Map view: markers inside a bounding box")
def map_view(min_lat: float = Query(..., ge=-90, le=90), max_lat: float = Query(..., ge=-90, le=90), min_lng: float = Query(..., ge=-180, le=180),
             max_lng: float = Query(..., ge=-180, le=180), limit: int = Query(200, ge=1, le=500), filters: dict = Depends(_filters), db: Session = Depends(get_db)):
    return listing_service.map_markers(db, min_lat=min_lat, max_lat=max_lat, min_lng=min_lng, max_lng=max_lng, limit=limit, **filters)


@router.get("/mine", response_model=ListingPage)
def mine(limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models import Listing
    q = db.query(Listing).filter(Listing.owner_id == user.id)
    return {"items": [listing_service.listing_out(db, l, user.id) for l in q.order_by(Listing.id.desc()).offset(offset).limit(limit).all()],
            "total": q.count(), "limit": limit, "offset": offset}


@router.get("/favorites", response_model=ListingPage, summary="Your shortlist")
def favorites(limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return listing_service.list_favorites(db, user, limit, offset)


@router.get("/{listing_id}", response_model=ListingOut)
def get_one(listing_id: int, user: Optional[User] = Depends(get_optional_user), db: Session = Depends(get_db)):
    return listing_service.listing_out(db, listing_service.get_listing(db, listing_id), user.id if user else None)


@router.patch("/{listing_id}", response_model=ListingOut)
def update(listing_id: int, body: ListingUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return listing_service.listing_out(db, listing_service.update_listing(db, user, listing_id, body), user.id)


@router.delete("/{listing_id}", response_model=Message)
def delete(listing_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    listing_service.delete_listing(db, user, listing_id)
    return {"message": "Listing deleted"}


@router.put("/{listing_id}/favorite", response_model=Message)
def favorite(listing_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    listing_service.add_favorite(db, user, listing_id)
    return {"message": "Added to shortlist"}


@router.delete("/{listing_id}/favorite", response_model=Message)
def unfavorite(listing_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    listing_service.remove_favorite(db, user, listing_id)
    return {"message": "Removed from shortlist"}


@router.post("/{listing_id}/photos", response_model=Photo, status_code=201)
def add_photo(listing_id: int, file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return listing_service.add_photo(db, user, listing_id, file)


@router.delete("/{listing_id}/photos/{photo_id}", response_model=Message)
def delete_photo(listing_id: int, photo_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    listing_service.delete_photo(db, user, listing_id, photo_id)
    return {"message": "Photo deleted"}
