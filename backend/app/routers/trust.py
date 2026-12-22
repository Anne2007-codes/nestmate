from typing import List

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models import User
from app.schemas.common import Message
from app.schemas.misc import NotificationPage
from app.schemas.social import BlockIn, BlockOut, ReportIn, ReportOut, ReviewIn, ReviewPage
from app.services import notification_service, trust_service

router = APIRouter(tags=["Trust, safety & notifications"])


@router.post("/blocks", response_model=Message, status_code=201)
def block(body: BlockIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    trust_service.block_user(db, user, body.user_id)
    return {"message": "User blocked"}


@router.delete("/blocks/{user_id}", response_model=Message)
def unblock(user_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    trust_service.unblock_user(db, user, user_id)
    return {"message": "User unblocked"}


@router.get("/blocks", response_model=List[BlockOut])
def blocks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return trust_service.list_blocks(db, user.id)


@router.post("/reports", response_model=ReportOut, status_code=201, summary="Report a user, listing or tiffin provider for admin review")
def report(body: ReportIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return trust_service.create_report(db, user, body)


@router.put("/users/{user_id}/reviews", response_model=Message, summary="Review a past flatmate")
def review(user_id: int, body: ReviewIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    trust_service.review_user(db, user, user_id, body.rating, body.comment)
    return {"message": "Review saved"}


@router.get("/users/{user_id}/reviews", response_model=ReviewPage)
def reviews(user_id: int, limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items, total, avg = trust_service.list_reviews(db, user_id, limit, offset)
    return {"items": items, "total": total, "average_rating": avg}


@router.get("/notifications", response_model=NotificationPage)
def notifications(unread_only: bool = False, limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0),
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items, total, unread = notification_service.list_notifications(db, user.id, unread_only, limit, offset)
    return {"items": items, "total": total, "unread": unread}


@router.post("/notifications/read-all", response_model=Message)
def read_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"message": f"{notification_service.mark_all_read(db, user.id)} notification(s) marked as read"}


@router.post("/notifications/{notification_id}/read", response_model=Message)
def read_one(notification_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notification_service.mark_read(db, user.id, notification_id)
    return {"message": "Marked as read"}
