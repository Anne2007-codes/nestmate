"""JWT helpers and HMAC hashing for OTPs."""
import hashlib
import hmac
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict

import jwt

from app.core.config import settings
from app.core.exceptions import Unauthorized

ALGORITHM = "HS256"


def _encode(sub: int, token_type: str, ttl: timedelta, token_version: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(sub), "type": token_type, "tv": token_version,
        "iat": now, "exp": now + ttl, "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=ALGORITHM)


def create_access_token(user_id: int, token_version: int) -> str:
    return _encode(user_id, "access", timedelta(minutes=settings.ACCESS_TOKEN_MINUTES), token_version)


def create_refresh_token(user_id: int, token_version: int) -> str:
    return _encode(user_id, "refresh", timedelta(days=settings.REFRESH_TOKEN_DAYS), token_version)


def decode_token(token: str, expected_type: str) -> Dict[str, Any]:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise Unauthorized("Token has expired", code="token_expired")
    except jwt.PyJWTError:
        raise Unauthorized("Invalid token", code="invalid_token")
    if payload.get("type") != expected_type:
        raise Unauthorized("Wrong token type", code="invalid_token")
    return payload


def hash_otp(identifier: str, purpose: str, code: str) -> str:
    msg = f"{identifier}:{purpose}:{code}".encode()
    return hmac.new(settings.SECRET_KEY.encode(), msg, hashlib.sha256).hexdigest()
