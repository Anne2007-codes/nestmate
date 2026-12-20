"""Firebase Cloud Messaging (HTTP v1) delivery using a service-account key."""
import json
import logging
import threading
import time
from typing import Optional

import httpx
import jwt

from app.core.config import settings
from app.core.database import SessionLocal
from app.models import DeviceToken

logger = logging.getLogger("nestmate.push")
_token_lock = threading.Lock()
_cached: dict = {"token": None, "exp": 0.0}
SCOPE = "https://www.googleapis.com/auth/firebase.messaging"


def is_configured() -> bool:
    return bool(settings.FCM_PROJECT_ID and settings.FCM_SERVICE_ACCOUNT_FILE)


def _access_token() -> str:
    with _token_lock:
        if _cached["token"] and _cached["exp"] - 60 > time.time():
            return _cached["token"]
        with open(settings.FCM_SERVICE_ACCOUNT_FILE, "r", encoding="utf-8") as fh:
            account = json.load(fh)
        now = int(time.time())
        assertion = jwt.encode(
            {"iss": account["client_email"], "scope": SCOPE, "aud": account["token_uri"], "iat": now, "exp": now + 3600},
            account["private_key"], algorithm="RS256",
        )
        response = httpx.post(
            account["token_uri"],
            data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion},
            timeout=10,
        )
        response.raise_for_status()
        payload = response.json()
        _cached["token"] = payload["access_token"]
        _cached["exp"] = time.time() + int(payload.get("expires_in", 3600))
        return _cached["token"]


def send_to_user(user_id: int, title: str, body: str, data: Optional[dict] = None) -> None:
    db = SessionLocal()
    try:
        tokens = db.query(DeviceToken).filter(DeviceToken.user_id == user_id).all()
        if not tokens:
            return
        try:
            access_token = _access_token()
        except Exception:
            logger.exception("Could not obtain FCM access token")
            return
        url = f"https://fcm.googleapis.com/v1/projects/{settings.FCM_PROJECT_ID}/messages:send"
        stringified = {k: str(v) for k, v in (data or {}).items()}
        for device in tokens:
            message = {"message": {"token": device.token, "notification": {"title": title, "body": body}, "data": stringified}}
            try:
                response = httpx.post(url, json=message, headers={"Authorization": f"Bearer {access_token}"}, timeout=10)
                if response.status_code in (400, 404) and "UNREGISTERED" in response.text:
                    db.delete(device)
                elif response.status_code >= 400:
                    logger.warning("FCM rejected message (%s): %s", response.status_code, response.text[:200])
            except httpx.HTTPError:
                logger.exception("FCM request failed")
        db.commit()
    finally:
        db.close()
