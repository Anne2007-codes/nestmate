from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_premium
from app.models import User
from app.schemas.misc import PremiumStatus
from app.schemas.profile import ProfileOut
from app.services import premium_service, profile_service

router = APIRouter(prefix="/premium", tags=["Premium"])


@router.get("", response_model=PremiumStatus)
def status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return premium_service.status(db, user.id)


@router.post("/boost", response_model=ProfileOut, summary="Premium: boost your profile in discovery")
def boost(user: User = Depends(require_premium), db: Session = Depends(get_db)):
    return profile_service.profile_out(db, premium_service.boost_profile(db, user.id))
