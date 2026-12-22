"""Sign-up / login via OTP, token refresh, linking a second identifier, account deletion."""
import logging
from typing import Tuple

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import BadRequest, Conflict, Forbidden
from app.core.security import create_access_token, create_refresh_token, decode_token
from app.core.timeutils import now_utc
from app.models import DeviceToken, IdentityDocument, Media, Notification, Profile, User
from app.services import otp_service, storage_service

logger = logging.getLogger("nestmate.auth")


def issue_tokens(user: User) -> dict:
    return {
        "access_token": create_access_token(user.id, user.token_version),
        "refresh_token": create_refresh_token(user.id, user.token_version),
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_MINUTES * 60,
    }


def _find_user(db: Session, kind: str, value: str) -> User | None:
    column = User.email if kind == "email" else User.phone
    return db.query(User).filter(column == value).first()


def verify_and_login(db: Session, identifier: str, code: str, full_name: str | None, role: str) -> Tuple[User, bool]:
    value = otp_service.verify_otp(db, identifier, "auth", code)
    kind = "email" if "@" in value else "phone"
    user = _find_user(db, kind, value)
    is_new = user is None
    if is_new:
        if not full_name:
            raise BadRequest("full_name is required to create a new account", code="full_name_required")
        user = User(full_name=full_name, role=role)
        setattr(user, kind, value)
        db.add(user)
    if not is_new and not user.is_active:
        raise Forbidden("This account is suspended", code="account_suspended")
    if kind == "email" and value in settings.admin_emails_list:
        user.role = "admin"
    user.last_login_at = now_utc()
    db.commit()
    logger.info("User %s %s via %s", user.id, "registered" if is_new else "logged in", kind)
    return user, is_new


def refresh(db: Session, refresh_token: str) -> User:
    payload = decode_token(refresh_token, "refresh")
    user = db.get(User, int(payload["sub"]))
    from app.core.exceptions import Unauthorized
    if not user or payload.get("tv") != user.token_version:
        raise Unauthorized("Session is no longer valid", code="invalid_token")
    if not user.is_active:
        raise Forbidden("This account is suspended", code="account_suspended")
    return user


def logout_all(db: Session, user: User) -> None:
    user.token_version += 1
    db.commit()


def request_link(db: Session, user: User, identifier: str) -> dict:
    kind, value = otp_service.normalize_identifier(identifier)
    if getattr(user, kind):
        raise Conflict(f"Your account already has a {kind}", code="already_linked")
    if _find_user(db, kind, value):
        raise Conflict(f"This {kind} belongs to another account", code="identifier_taken")
    return otp_service.request_otp(db, value, "link")


def confirm_link(db: Session, user: User, identifier: str, code: str) -> User:
    value = otp_service.verify_otp(db, identifier, "link", code)
    kind = "email" if "@" in value else "phone"
    if getattr(user, kind):
        raise Conflict(f"Your account already has a {kind}", code="already_linked")
    if _find_user(db, kind, value):
        raise Conflict(f"This {kind} belongs to another account", code="identifier_taken")
    setattr(user, kind, value)
    db.commit()
    return user


def delete_account(db: Session, user: User) -> None:
    """Erase personal data; rows other people depend on (messages, orders) are kept but anonymised."""
    for media in db.query(Media).filter(Media.owner_id == user.id).all():
        storage_service.delete_media(db, media)
    db.query(IdentityDocument).filter(IdentityDocument.user_id == user.id).delete()
    db.query(DeviceToken).filter(DeviceToken.user_id == user.id).delete()
    db.query(Notification).filter(Notification.user_id == user.id).delete()
    db.query(Profile).filter(Profile.user_id == user.id).delete()
    user.full_name = "Deleted user"
    user.email = user.phone = user.college_email = None
    user.college_email_verified = False
    user.id_verification_status = "unverified"
    user.is_active = False
    user.suspended_reason = "account_deleted"
    user.token_version += 1
    db.commit()
