"""Matches, chat, phone-number consent and meet-up scheduling."""
from datetime import datetime
from typing import Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequest, Conflict, Forbidden, NotFound
from app.core.timeutils import now_utc
from app.models import Match, Meetup, Message, Profile, User
from app.services import notification_service, storage_service, trust_service

ICEBREAKERS = [
    "Early bird or night owl?",
    "How do you usually spend a weekend at home?",
    "What does a clean shared kitchen look like to you?",
    "Are you more of a cook-at-home or order-in person?",
    "How do you feel about guests staying over?",
    "Do you work from home, and what do you need for a quiet workday?",
    "What's one house rule you'd like us to agree on from day one?",
    "How would you like to split groceries and bills?",
    "Would you be interested in sharing a tiffin plan?",
    "What's your ideal noise level in the evenings?",
]


def other_id(match: Match, user_id: int) -> int:
    return match.user_b_id if match.user_a_id == user_id else match.user_a_id


def get_match(db: Session, match_id: int, user: User, require_active: bool = True) -> Match:
    match = db.get(Match, match_id)
    if not match or user.id not in (match.user_a_id, match.user_b_id):
        raise NotFound("Match not found")
    if require_active and not match.is_active:
        raise Forbidden("This conversation is no longer available", code="match_inactive")
    return match


def _unread(db: Session, match_id: int, user_id: int) -> int:
    return db.query(func.count(Message.id)).filter(Message.match_id == match_id, Message.sender_id != user_id, Message.read_at.is_(None)).scalar()


def _phone_consents(match: Match, user_id: int) -> tuple[bool, bool]:
    mine = match.phone_consent_a if match.user_a_id == user_id else match.phone_consent_b
    theirs = match.phone_consent_b if match.user_a_id == user_id else match.phone_consent_a
    return mine, theirs


def match_out(db: Session, match: Match, user_id: int) -> dict:
    oid = other_id(match, user_id)
    other = db.get(User, oid)
    profile = db.query(Profile).filter(Profile.user_id == oid).first()
    photos = storage_service.photos_for(db, "profile", profile.id) if profile else []
    last = db.query(Message).filter(Message.match_id == match.id).order_by(Message.id.desc()).first()
    mine, theirs = _phone_consents(match, user_id)
    return {
        "id": match.id, "other_user": {"user_id": oid, "full_name": other.full_name, "is_verified": other.is_verified,
                                         "photo": photos[0]["url"] if photos else None, "city": profile.city if profile else None},
        "compatibility_score": match.compatibility_score, "created_at": match.created_at, "is_active": match.is_active,
        "last_message": None if not last else {"body": last.body[:120], "sender_id": last.sender_id, "created_at": last.created_at},
        "unread_count": _unread(db, match.id, user_id),
        "phone_consent": {"you": mine, "them": theirs, "shared": mine and theirs},
    }


def list_matches(db: Session, user: User) -> list[dict]:
    matches = (db.query(Match).filter(or_(Match.user_a_id == user.id, Match.user_b_id == user.id), Match.is_active.is_(True))
               .order_by(func.coalesce(Match.last_message_at, Match.created_at).desc()).all())
    return [match_out(db, m, user.id) for m in matches]


def message_out(m: Message) -> dict:
    return {"id": m.id, "match_id": m.match_id, "sender_id": m.sender_id, "body": m.body, "created_at": m.created_at, "read_at": m.read_at}


def send_message(db: Session, match_id: int, sender: User, body: str) -> tuple[Message, int]:
    match = get_match(db, match_id, sender)
    oid = other_id(match, sender.id)
    if trust_service.is_blocked(db, sender.id, oid):
        raise Forbidden("You cannot message this user", code="blocked")
    body = body.strip()
    if not body:
        raise BadRequest("Message cannot be empty")
    message = Message(match_id=match.id, sender_id=sender.id, body=body)
    db.add(message)
    match.last_message_at = now_utc()
    db.flush()
    notification_service.notify(db, oid, "message", f"New message from {sender.full_name}", body[:120], {"match_id": match.id, "message_id": message.id})
    db.commit()
    return message, oid


def list_messages(db: Session, match_id: int, user: User, before_id: Optional[int], limit: int) -> list[Message]:
    match = get_match(db, match_id, user, require_active=False)
    now = now_utc()
    db.query(Message).filter(Message.match_id == match.id, Message.sender_id != user.id, Message.read_at.is_(None)).update({"read_at": now})
    db.commit()
    query = db.query(Message).filter(Message.match_id == match.id)
    if before_id:
        query = query.filter(Message.id < before_id)
    return list(reversed(query.order_by(Message.id.desc()).limit(limit).all()))


def set_phone_consent(db: Session, match_id: int, user: User, consent: bool) -> dict:
    match = get_match(db, match_id, user)
    if consent and not user.phone:
        raise BadRequest("Add a phone number to your account first (POST /auth/link-identifier/request)", code="phone_missing")
    if match.user_a_id == user.id:
        match.phone_consent_a = consent
    else:
        match.phone_consent_b = consent
    oid = other_id(match, user.id)
    if consent:
        notification_service.notify(db, oid, "phone_consent", f"{user.full_name} is ready to share their number",
                                    "Agree to share yours and both numbers will unlock.", {"match_id": match.id})
    db.commit()
    return contact_info(db, match.id, user)


def contact_info(db: Session, match_id: int, user: User) -> dict:
    match = get_match(db, match_id, user)
    mine, theirs = _phone_consents(match, user.id)
    other = db.get(User, other_id(match, user.id))
    shared = mine and theirs and bool(other.phone)
    return {"you_consented": mine, "they_consented": theirs, "phone_shared": shared, "phone": other.phone if shared else None}


def meetup_out(m: Meetup) -> dict:
    return {"id": m.id, "match_id": m.match_id, "proposer_id": m.proposer_id, "kind": m.kind, "scheduled_at": m.scheduled_at,
            "location_or_link": m.location_or_link, "notes": m.notes, "status": m.status}


def propose_meetup(db: Session, match_id: int, user: User, kind: str, scheduled_at: datetime, location: Optional[str], notes: Optional[str]) -> Meetup:
    match = get_match(db, match_id, user)
    if scheduled_at <= now_utc():
        raise BadRequest("Meet-up time must be in the future", code="invalid_time")
    meetup = Meetup(match_id=match.id, proposer_id=user.id, kind=kind, scheduled_at=scheduled_at, location_or_link=location, notes=notes)
    db.add(meetup)
    db.flush()
    notification_service.notify(db, other_id(match, user.id), "meetup", f"{user.full_name} proposed a meet-up",
                                f"{kind.replace('_', ' ').title()} on {scheduled_at:%d %b %H:%M} UTC", {"match_id": match.id, "meetup_id": meetup.id})
    db.commit()
    return meetup


def respond_meetup(db: Session, meetup_id: int, user: User, action: str) -> Meetup:
    meetup = db.get(Meetup, meetup_id)
    if not meetup:
        raise NotFound("Meet-up not found")
    match = get_match(db, meetup.match_id, user)
    if meetup.status not in ("proposed", "accepted"):
        raise Conflict(f"Meet-up is already {meetup.status}", code="invalid_state")
    if action == "cancel":
        meetup.status = "cancelled"
    else:
        if meetup.proposer_id == user.id:
            raise Forbidden("Only the other person can accept or decline your proposal")
        if meetup.status != "proposed":
            raise Conflict("Meet-up is already accepted", code="invalid_state")
        meetup.status = "accepted" if action == "accept" else "declined"
    notification_service.notify(db, other_id(match, user.id), "meetup", f"Meet-up {meetup.status}", f"{user.full_name} {meetup.status} the meet-up.",
                                {"match_id": match.id, "meetup_id": meetup.id})
    db.commit()
    return meetup


def list_meetups(db: Session, match_id: int, user: User) -> list[Meetup]:
    match = get_match(db, match_id, user, require_active=False)
    return db.query(Meetup).filter(Meetup.match_id == match.id).order_by(Meetup.scheduled_at).all()
