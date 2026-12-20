from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models import Profile, User
from app.schemas.auth import (
    AuthResult, DeviceRegister, LinkConfirm, OTPRequest, OTPRequestResult, RefreshRequest, TokenPair, UpdateMe, UserOut, VerifyOTPRequest,
)
from app.schemas.common import Message
from app.services import auth_service, notification_service, otp_service, premium_service

router = APIRouter(tags=["Auth & account"])


def build_user_out(db: Session, user: User) -> dict:
    return {
        "id": user.id, "full_name": user.full_name, "email": user.email, "phone": user.phone, "role": user.role, "is_verified": user.is_verified,
        "college_email": user.college_email if user.college_email_verified else None, "college_email_verified": user.college_email_verified,
        "id_verification_status": user.id_verification_status, "is_premium": premium_service.is_premium(db, user.id),
        "has_profile": db.query(Profile.id).filter(Profile.user_id == user.id).first() is not None, "created_at": user.created_at,
    }


@router.post("/auth/request-otp", response_model=OTPRequestResult, summary="Send a sign-up / login OTP to a phone or email")
def request_otp(body: OTPRequest, db: Session = Depends(get_db)):
    return otp_service.request_otp(db, body.identifier, "auth")


@router.post("/auth/verify-otp", response_model=AuthResult, summary="Verify the OTP; creates the account on first use")
def verify_otp(body: VerifyOTPRequest, db: Session = Depends(get_db)):
    user, is_new = auth_service.verify_and_login(db, body.identifier, body.code, body.full_name, body.role.value)
    return {"user": build_user_out(db, user), "tokens": auth_service.issue_tokens(user), "is_new_user": is_new}


@router.post("/auth/refresh", response_model=TokenPair, summary="Exchange a refresh token for new tokens")
def refresh(body: RefreshRequest, db: Session = Depends(get_db)):
    return auth_service.issue_tokens(auth_service.refresh(db, body.refresh_token))


@router.post("/auth/logout-all", response_model=Message, summary="Invalidate every session of the current user")
def logout_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    auth_service.logout_all(db, user)
    return {"message": "Signed out everywhere"}


@router.post("/auth/link-identifier/request", response_model=OTPRequestResult, summary="Add the missing phone/email to your account (step 1)")
def link_request(body: OTPRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return auth_service.request_link(db, user, body.identifier)


@router.post("/auth/link-identifier/confirm", response_model=UserOut, summary="Add the missing phone/email to your account (step 2)")
def link_confirm(body: LinkConfirm, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return build_user_out(db, auth_service.confirm_link(db, user, body.identifier, body.code))


@router.get("/users/me", response_model=UserOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return build_user_out(db, user)


@router.patch("/users/me", response_model=UserOut)
def update_me(body: UpdateMe, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.full_name:
        user.full_name = body.full_name.strip()
        db.commit()
    return build_user_out(db, user)


@router.delete("/users/me", response_model=Message, summary="Delete your account and personal data")
def delete_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    auth_service.delete_account(db, user)
    return {"message": "Your account and personal data have been deleted"}


@router.post("/users/me/devices", response_model=Message, summary="Register a push-notification device token")
def register_device(body: DeviceRegister, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notification_service.register_device(db, user.id, body.token, body.platform)
    return {"message": "Device registered"}


@router.delete("/users/me/devices", response_model=Message)
def unregister_device(token: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notification_service.unregister_device(db, user.id, token)
    return {"message": "Device removed"}
