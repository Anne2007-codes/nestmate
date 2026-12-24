from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user, require_premium
from app.models import User
from app.models.enums import Furnishing, RoomStatus, RoomType
from app.schemas.social import DiscoveryPage, LikesPage, SwipeIn, SwipeQuota, SwipeResult
from app.services import demo_service, discovery_service

router = APIRouter(prefix="/discovery", tags=["Discovery & swiping"])


@router.get("", response_model=DiscoveryPage, summary="Swipe cards ranked by compatibility; dealbreaker clashes are excluded")
def discover(mode: Optional[RoomStatus] = Query(None, description="has_room = show people who have a room; needs_room = people looking for one"),
             area: Optional[str] = None, city: Optional[str] = None, min_rent: Optional[float] = Query(None, ge=0), max_rent: Optional[float] = Query(None, ge=0),
             room_type: Optional[RoomType] = None, furnishing: Optional[Furnishing] = None, tiffin_included: Optional[bool] = None,
             min_score: Optional[int] = Query(None, ge=0, le=100), limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0),
             user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if settings.DEMO_MODE:
        demo_service.populate_for(db, user)
    return discovery_service.discover(db, user, mode=mode.value if mode else None, area=area, city=city, min_rent=min_rent, max_rent=max_rent,
                                      room_type=room_type.value if room_type else None, furnishing=furnishing.value if furnishing else None,
                                      tiffin_included=tiffin_included, min_score=min_score, limit=limit, offset=offset)


@router.post("/swipes", response_model=SwipeResult, status_code=201, summary="Swipe right (like) or left (skip)")
def swipe(body: SwipeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return discovery_service.swipe(db, user, body.target_user_id, body.direction.value)


@router.get("/quota", response_model=SwipeQuota)
def quota(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return discovery_service.quota(db, user.id)


@router.get("/likes-me", response_model=LikesPage, summary="Premium: who liked me")
def likes_me(limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0), user: User = Depends(require_premium), db: Session = Depends(get_db)):
    return discovery_service.who_liked_me(db, user, limit, offset)