"""Blocking, reporting and flatmate reviews."""
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequest, Conflict, Forbidden, NotFound
from app.models import Block, Flat, FlatMember, Listing, Match, Report, TiffinProvider, User, UserReview


def blocked_user_ids(db: Session, user_id: int) -> set[int]:
    """Everyone who blocked me or whom I blocked."""
    rows = db.query(Block.blocker_id, Block.blocked_id).filter(or_(Block.blocker_id == user_id, Block.blocked_id == user_id)).all()
    return {b if a == user_id else a for a, b in rows}


def is_blocked(db: Session, a: int, b: int) -> bool:
    return db.query(Block.id).filter(or_((Block.blocker_id == a) & (Block.blocked_id == b), (Block.blocker_id == b) & (Block.blocked_id == a))).first() is not None


def block_user(db: Session, user: User, target_id: int) -> Block:
    if target_id == user.id:
        raise BadRequest("You cannot block yourself")
    if not db.get(User, target_id):
        raise NotFound("User not found")
    existing = db.query(Block).filter(Block.blocker_id == user.id, Block.blocked_id == target_id).first()
    if existing:
        return existing
    block = Block(blocker_id=user.id, blocked_id=target_id)
    db.add(block)
    a, b = sorted((user.id, target_id))
    match = db.query(Match).filter(Match.user_a_id == a, Match.user_b_id == b).first()
    if match:
        match.is_active = False
    db.commit()
    return block


def unblock_user(db: Session, user: User, target_id: int) -> None:
    removed = db.query(Block).filter(Block.blocker_id == user.id, Block.blocked_id == target_id).delete()
    if not removed:
        raise NotFound("You have not blocked this user")
    a, b = sorted((user.id, target_id))
    if not is_blocked(db, user.id, target_id):
        match = db.query(Match).filter(Match.user_a_id == a, Match.user_b_id == b).first()
        if match:
            match.is_active = True
    db.commit()


def list_blocks(db: Session, user_id: int):
    rows = db.query(Block, User).join(User, User.id == Block.blocked_id).filter(Block.blocker_id == user_id).order_by(Block.id.desc()).all()
    return [{"user_id": u.id, "full_name": u.full_name, "blocked_at": b.created_at} for b, u in rows]


def create_report(db: Session, user: User, data) -> Report:
    targets = [t for t in (data.target_user_id, data.listing_id, data.provider_id) if t is not None]
    if len(targets) != 1:
        raise BadRequest("Provide exactly one of target_user_id, listing_id or provider_id", code="invalid_target")
    if data.target_user_id is not None:
        if data.target_user_id == user.id:
            raise BadRequest("You cannot report yourself")
        if not db.get(User, data.target_user_id):
            raise NotFound("User not found")
    if data.listing_id is not None and not db.get(Listing, data.listing_id):
        raise NotFound("Listing not found")
    if data.provider_id is not None and not db.get(TiffinProvider, data.provider_id):
        raise NotFound("Provider not found")
    duplicate = db.query(Report).filter(
        Report.reporter_id == user.id, Report.status == "open", Report.target_user_id == data.target_user_id,
        Report.listing_id == data.listing_id, Report.provider_id == data.provider_id).first()
    if duplicate:
        raise Conflict("You already have an open report for this", code="duplicate_report")
    report = Report(reporter_id=user.id, target_user_id=data.target_user_id, listing_id=data.listing_id,
                    provider_id=data.provider_id, reason=data.reason.value, details=data.details)
    db.add(report)
    db.commit()
    return report


def _shared_flat(db: Session, a: int, b: int) -> Flat | None:
    flats_a = db.query(FlatMember.flat_id).filter(FlatMember.user_id == a, FlatMember.status.in_(["active", "left"]))
    return (db.query(Flat).join(FlatMember, FlatMember.flat_id == Flat.id)
            .filter(FlatMember.user_id == b, FlatMember.status.in_(["active", "left"]), Flat.id.in_(flats_a.scalar_subquery())).first())


def review_user(db: Session, user: User, reviewee_id: int, rating: int, comment: str | None) -> UserReview:
    if reviewee_id == user.id:
        raise BadRequest("You cannot review yourself")
    if not db.get(User, reviewee_id):
        raise NotFound("User not found")
    flat = _shared_flat(db, user.id, reviewee_id)
    if not flat:
        raise Forbidden("You can only review people you have shared a flat with on Nestmate", code="not_flatmates")
    review = db.query(UserReview).filter(UserReview.reviewer_id == user.id, UserReview.reviewee_id == reviewee_id).first()
    if review:
        review.rating, review.comment, review.flat_id = rating, comment, flat.id
    else:
        review = UserReview(reviewer_id=user.id, reviewee_id=reviewee_id, flat_id=flat.id, rating=rating, comment=comment)
        db.add(review)
    db.commit()
    return review


def list_reviews(db: Session, user_id: int, limit: int, offset: int):
    base = db.query(UserReview, User).join(User, User.id == UserReview.reviewer_id).filter(UserReview.reviewee_id == user_id)
    total = base.count()
    rows = base.order_by(UserReview.id.desc()).offset(offset).limit(limit).all()
    avg = db.query(func.avg(UserReview.rating)).filter(UserReview.reviewee_id == user_id).scalar()
    items = [{"id": r.id, "reviewer_id": u.id, "reviewer_name": u.full_name, "rating": r.rating, "comment": r.comment, "created_at": r.created_at} for r, u in rows]
    return items, total, round(float(avg), 2) if avg is not None else None
