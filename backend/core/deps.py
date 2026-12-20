"""FastAPI dependencies: current user, role checks, provider/premium guards."""
from typing import Optional

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import Forbidden, NotFound, PaymentRequired, Unauthorized
from app.core.security import decode_token
from app.models import TiffinProvider, User

bearer_scheme = HTTPBearer(auto_error=False, description="JWT access token from /auth/verify-otp")


def user_from_token(db: Session, token: str) -> User:
    payload = decode_token(token, "access")
    user = db.get(User, int(payload["sub"]))
    if not user or payload.get("tv") != user.token_version:
        raise Unauthorized("Session is no longer valid", code="invalid_token")
    if not user.is_active:
        raise Forbidden("This account is suspended", code="account_suspended")
    return user


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise Unauthorized("Authentication required")
    return user_from_token(db, credentials.credentials)


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise Forbidden("Administrator access required")
    return user


def get_current_provider(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> TiffinProvider:
    if user.role != "provider":
        raise Forbidden("Tiffin provider account required")
    provider = db.query(TiffinProvider).filter(TiffinProvider.user_id == user.id).first()
    if not provider:
        raise NotFound("Create your provider profile first (POST /providers/me)", code="provider_profile_missing")
    return provider


def require_premium(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    from app.services import premium_service
    if not premium_service.is_premium(db, user.id):
        raise PaymentRequired("This feature requires a Nestmate Premium subscription")
    return user


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Optional[User]:
    if credentials is None:
        return None
    return user_from_token(db, credentials.credentials)
