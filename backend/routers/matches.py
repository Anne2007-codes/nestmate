import logging
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal, get_db
from app.core.deps import get_current_user, user_from_token
from app.core.exceptions import AppError
from app.models import User
from app.schemas.common import Message
from app.schemas.social import (
    ContactInfo, MatchOut, MeetupIn, MeetupOut, MeetupRespond, MessageIn, MessageOut, PhoneConsentIn,
)
from app.services import demo_service, match_service
from app.services.realtime import manager

logger = logging.getLogger("nestmate.chat")
router = APIRouter(tags=["Matches & chat"])


@router.get("/matches", response_model=List[MatchOut])
def my_matches(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if settings.DEMO_MODE:
        demo_service.populate_for(db, user)
    return match_service.list_matches(db, user)


@router.get("/matches/{match_id}", response_model=MatchOut)
def get_match(match_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return match_service.match_out(db, match_service.get_match(db, match_id, user, require_active=False), user.id)


@router.get("/chat/icebreakers", response_model=List[str])
def icebreakers():
    return match_service.ICEBREAKERS


@router.get("/matches/{match_id}/messages", response_model=List[MessageOut])
def messages(match_id: int, before_id: Optional[int] = None, limit: int = Query(50, ge=1, le=100),
             user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [match_service.message_out(m) for m in match_service.list_messages(db, match_id, user, before_id, limit)]


@router.post("/matches/{match_id}/messages", response_model=MessageOut, status_code=201)
async def send_message(match_id: int, body: MessageIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    message, recipient = await run_in_threadpool(match_service.send_message, db, match_id, user, body.body)
    payload = match_service.message_out(message)
    if settings.DEMO_MODE:
        await run_in_threadpool(demo_service.auto_reply, db, match_id, recipient)
    await manager.send_to_user(recipient, {"event": "message", "data": jsonable(payload)})
    return payload


def jsonable(payload: dict) -> dict:
    return {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in payload.items()}


@router.put("/matches/{match_id}/phone-consent", response_model=ContactInfo, summary="Agree (or withdraw) to share your phone number")
def phone_consent(match_id: int, body: PhoneConsentIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return match_service.set_phone_consent(db, match_id, user, body.consent)


@router.get("/matches/{match_id}/contact", response_model=ContactInfo, summary="The other person's phone number, only once both agreed")
def contact(match_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return match_service.contact_info(db, match_id, user)


@router.post("/matches/{match_id}/meetups", response_model=MeetupOut, status_code=201, summary="Propose a video call or in-person meet-up")
def propose(match_id: int, body: MeetupIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return match_service.meetup_out(match_service.propose_meetup(db, match_id, user, body.kind.value, body.scheduled_at, body.location_or_link, body.notes))


@router.get("/matches/{match_id}/meetups", response_model=List[MeetupOut])
def meetups(match_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [match_service.meetup_out(m) for m in match_service.list_meetups(db, match_id, user)]


@router.post("/meetups/{meetup_id}/respond", response_model=MeetupOut)
def respond(meetup_id: int, body: MeetupRespond, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return match_service.meetup_out(match_service.respond_meetup(db, meetup_id, user, body.action))


def _auth_ws(token: str) -> Optional[int]:
    db = SessionLocal()
    try:
        return user_from_token(db, token).id
    except AppError:
        return None
    finally:
        db.close()


def _ws_send(user_id: int, match_id: int, body: str):
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        message, recipient = match_service.send_message(db, match_id, user, body)
        return match_service.message_out(message), recipient
    finally:
        db.close()


@router.websocket("/ws/chat")
async def chat_socket(websocket: WebSocket, token: str):
    """Connect with ?token=<access token>. Send {"match_id": 1, "body": "hi"}; receive {"event": "message", "data": {...}}."""
    user_id = await run_in_threadpool(_auth_ws, token)
    if user_id is None:
        await websocket.close(code=4401)
        return
    await websocket.accept()
    await manager.connect(user_id, websocket)
    try:
        while True:
            data = await websocket.receive_json()
            try:
                match_id, body = int(data["match_id"]), str(data["body"])
                message, recipient = await run_in_threadpool(_ws_send, user_id, match_id, body)
            except AppError as exc:
                await websocket.send_json({"event": "error", "error": {"code": exc.code, "message": exc.message}})
                continue
            except (KeyError, ValueError, TypeError):
                await websocket.send_json({"event": "error", "error": {"code": "bad_message", "message": 'Expected {"match_id": int, "body": str}'}})
                continue
            payload = jsonable(message)
            await websocket.send_json({"event": "sent", "data": payload})
            await manager.send_to_user(recipient, {"event": "message", "data": payload})
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("WebSocket error")
    finally:
        await manager.disconnect(user_id, websocket)