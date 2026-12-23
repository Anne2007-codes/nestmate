"""In-app notifications. Push delivery (FCM) happens after the surrounding transaction commits."""
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from sqlalchemy import event, func
from sqlalchemy.orm import Session

from app.core.exceptions import NotFound
from app.models import DeviceToken, Notification

logger = logging.getLogger("nestmate.notifications")
_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="push")


def notify(db: Session, user_id: int, type_: str, title: str, body: str, data: Optional[dict] = None) -> Notification:
    notification = Notification(user_id=user_id, type=type_, title=title, body=body, data=data or {})
    db.add(notification)
    db.info.setdefault("pending_push", []).append((user_id, title, body, {"type": type_, **(data or {})}))
    return notification


@event.listens_for(Session, "after_commit")
def _dispatch_push(session: Session) -> None:
    pending = session.info.pop("pending_push", None)
    if not pending:
        return
    from app.services import push_service
    if not push_service.is_configured():
        return
    for user_id, title, body, data in pending:
        _executor.submit(push_service.send_to_user, user_id, title, body, data)


@event.listens_for(Session, "after_rollback")
def _discard_push(session: Session) -> None:
    session.info.pop("pending_push", None)


def list_notifications(db: Session, user_id: int, unread_only: bool, limit: int, offset: int):
    query = db.query(Notification).filter(Notification.user_id == user_id)
    if unread_only:
        query = query.filter(Notification.is_read.is_(False))
    total = query.count()
    items = query.order_by(Notification.id.desc()).offset(offset).limit(limit).all()
    unread = db.query(func.count(Notification.id)).filter(Notification.user_id == user_id, Notification.is_read.is_(False)).scalar()
    return items, total, unread


def mark_read(db: Session, user_id: int, notification_id: int) -> Notification:
    notification = db.query(Notification).filter(Notification.id == notification_id, Notification.user_id == user_id).first()
    if not notification:
        raise NotFound("Notification not found")
    notification.is_read = True
    db.commit()
    return notification


def mark_all_read(db: Session, user_id: int) -> int:
    count = db.query(Notification).filter(Notification.user_id == user_id, Notification.is_read.is_(False)).update({"is_read": True})
    db.commit()
    return count


def register_device(db: Session, user_id: int, token: str, platform: str) -> DeviceToken:
    existing = db.query(DeviceToken).filter(DeviceToken.token == token).first()
    if existing:
        existing.user_id = user_id
        existing.platform = platform
        device = existing
    else:
        device = DeviceToken(user_id=user_id, token=token, platform=platform)
        db.add(device)
    db.commit()
    return device


def unregister_device(db: Session, user_id: int, token: str) -> None:
    db.query(DeviceToken).filter(DeviceToken.token == token, DeviceToken.user_id == user_id).delete()
    db.commit()
