"""One-time-password generation, delivery and verification."""
import hmac
import logging
import re
import secrets
import smtplib
from datetime import timedelta
from email.message import EmailMessage
from typing import Tuple

import httpx
from email_validator import EmailNotValidError, validate_email
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import BadRequest, ServiceUnavailable, TooManyRequests
from app.core.security import hash_otp
from app.core.timeutils import now_utc
from app.models import OTPCode

logger = logging.getLogger("nestmate.otp")


def normalize_identifier(raw: str) -> Tuple[str, str]:
    """Return (kind, value) where kind is 'email' or 'phone'."""
    raw = (raw or "").strip()
    if not raw:
        raise BadRequest("Phone number or email is required", code="invalid_identifier")
    if "@" in raw:
        try:
            return "email", validate_email(raw, check_deliverability=False).normalized.lower()
        except EmailNotValidError as exc:
            raise BadRequest(f"Invalid email address: {exc}", code="invalid_identifier")
    digits = re.sub(r"[\s\-()]", "", raw)
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    if re.fullmatch(r"\d{10}", digits):
        digits = settings.DEFAULT_COUNTRY_CODE + digits
    if not re.fullmatch(r"\+\d{8,15}", digits):
        raise BadRequest("Invalid phone number. Use 10 digits or international format like +919876543210", code="invalid_identifier")
    return "phone", digits


def _send_email(to: str, subject: str, body: str) -> None:
    if not settings.SMTP_HOST:
        raise ServiceUnavailable("Email delivery is not configured on the server", code="delivery_not_configured")
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = settings.SMTP_FROM, to, subject
    message.set_content(body)
    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as smtp:
            if settings.SMTP_USE_TLS:
                smtp.starttls()
            if settings.SMTP_USERNAME:
                smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            smtp.send_message(message)
    except (smtplib.SMTPException, OSError) as exc:
        logger.error("SMTP delivery failed: %s", exc)
        raise ServiceUnavailable("Could not send the email right now. Please try again.", code="delivery_failed")


def _send_sms(to: str, body: str) -> None:
    if not (settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_FROM_NUMBER):
        raise ServiceUnavailable("SMS delivery is not configured on the server", code="delivery_not_configured")
    try:
        response = httpx.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_ACCOUNT_SID}/Messages.json",
            data={"To": to, "From": settings.TWILIO_FROM_NUMBER, "Body": body},
            auth=(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN), timeout=15,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.error("Twilio delivery failed: %s", exc)
        raise ServiceUnavailable("Could not send the SMS right now. Please try again.", code="delivery_failed")


def _deliver(kind: str, identifier: str, code: str) -> None:
    text = f"Your Nestmate verification code is {code}. It expires in {settings.OTP_TTL_MINUTES} minutes."
    if settings.OTP_DELIVERY == "console":
        logger.info("[OTP console delivery] %s -> %s", identifier, code)
    elif kind == "email":
        _send_email(identifier, "Your Nestmate verification code", text)
    elif settings.OTP_DELIVERY == "twilio":
        _send_sms(identifier, text)
    else:
        raise ServiceUnavailable("SMS delivery is not enabled; sign up with email or ask the admin to enable Twilio", code="delivery_not_configured")


def request_otp(db: Session, identifier: str, purpose: str) -> dict:
    kind, value = normalize_identifier(identifier)
    now = now_utc()
    recent = db.query(OTPCode).filter(OTPCode.identifier == value, OTPCode.created_at > now - timedelta(hours=1)).order_by(OTPCode.id.desc()).all()
    if recent:
        wait = settings.OTP_COOLDOWN_SECONDS - (now - recent[0].created_at).total_seconds()
        if wait > 0:
            raise TooManyRequests(f"Please wait {int(wait) + 1}s before requesting another code", details={"retry_after": int(wait) + 1})
    if len(recent) >= settings.OTP_MAX_PER_HOUR:
        raise TooManyRequests("Too many codes requested. Try again in an hour.", details={"retry_after": 3600})

    code = "".join(secrets.choice("0123456789") for _ in range(settings.OTP_LENGTH))
    db.add(OTPCode(identifier=value, purpose=purpose, code_hash=hash_otp(value, purpose, code), expires_at=now + timedelta(minutes=settings.OTP_TTL_MINUTES)))
    db.commit()
    _deliver(kind, value, code)
    result = {"identifier": value, "channel": kind, "expires_in_seconds": settings.OTP_TTL_MINUTES * 60}
    if settings.EXPOSE_OTP_IN_RESPONSE:
        result["debug_otp"] = code
    return result


def verify_otp(db: Session, identifier: str, purpose: str, code: str) -> str:
    """Validate and consume an OTP. Returns the normalised identifier."""
    _, value = normalize_identifier(identifier)
    now = now_utc()
    record = (
        db.query(OTPCode)
        .filter(OTPCode.identifier == value, OTPCode.purpose == purpose, OTPCode.consumed_at.is_(None), OTPCode.expires_at > now)
        .order_by(OTPCode.id.desc()).first()
    )
    if not record:
        raise BadRequest("Invalid or expired code", code="invalid_otp")
    record.attempts += 1
    if record.attempts > settings.OTP_MAX_ATTEMPTS:
        record.consumed_at = now
        db.commit()
        raise BadRequest("Too many wrong attempts. Request a new code.", code="otp_locked")
    if not hmac.compare_digest(record.code_hash, hash_otp(value, purpose, code.strip())):
        db.commit()
        raise BadRequest("Invalid or expired code", code="invalid_otp")
    record.consumed_at = now
    db.commit()
    return value
