from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.exceptions import NotFound
from app.models import Profile, User
from app.schemas.common import Message
from app.schemas.profile import CompatibilityOut, Photo, ProfileCard, ProfileIn, ProfileOut
from app.services import compatibility_service, profile_service, trust_service

router = APIRouter(prefix="/profiles", tags=["Profiles"])


@router.get("/me", response_model=ProfileOut)
def my_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return profile_service.profile_out(db, profile_service.get_profile(db, user.id))


@router.put("/me", response_model=ProfileOut, summary="Create or update your profile, lifestyle tags and dealbreakers")
def save_profile(body: ProfileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return profile_service.profile_out(db, profile_service.upsert_profile(db, user, body))


@router.post("/me/photos", response_model=Photo, status_code=201)
def upload_photo(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return profile_service.add_photo(db, user, file)


@router.delete("/me/photos/{photo_id}", response_model=Message)
def delete_photo(photo_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile_service.delete_photo(db, user, photo_id)
    return {"message": "Photo deleted"}


def _visible_user(db: Session, viewer: User, user_id: int):
    target = db.get(User, user_id)
    profile = db.query(Profile).filter(Profile.user_id == user_id).first()
    if not target or not target.is_active or not profile or trust_service.is_blocked(db, viewer.id, user_id):
        raise NotFound("Profile not found")
    return target, profile


@router.get("/{user_id}", response_model=ProfileCard, summary="View someone's profile card (with compatibility if you have a profile)")
def view_profile(user_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    target, profile = _visible_user(db, user, user_id)
    mine = db.query(Profile).filter(Profile.user_id == user.id).first()
    return profile_service.build_card(db, profile, target, mine if user_id != user.id else None)


@router.get("/{user_id}/compatibility", response_model=CompatibilityOut)
def compatibility(user_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _, profile = _visible_user(db, user, user_id)
    return compatibility_service.compute(profile_service.get_profile(db, user.id), profile)
