"""Demo mode: seed sample data and give each real user sample likes, matches and chats."""
import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.timeutils import now_utc
from app.models import Match, Message, Profile, Swipe, User
from app.services import compatibility_service

logger = logging.getLogger("nestmate.demo")

DEMO_SUFFIX = "@demo.nestmate.test"
CHATS = 3          # ready-made conversations per new user
PENDING_LIKES = 8  # sample profiles that match as soon as the user swipes right

OPENERS = [
    "Hi! I'm a sample profile, so my replies are automatic. Early bird or night owl?",
    "Hey, sample profile here. Would you share a tiffin plan with your flatmates?",
    "Hello! I'm a demo flatmate. How do you usually spend weekends at home?",
]
REPLIES = [
    "Sounds good to me! (automatic demo reply)",
    "Nice, I'm the same. (automatic demo reply)",
    "Tell me more about your ideal flat. (automatic demo reply)",
]


def seed_if_possible() -> None:
    try:
        from app.seed_demo import seed
        logger.info("Demo data ready: %s", seed(n_matches=3, n_flats=3))
    except Exception:
        logger.exception("Demo seeding failed")


def is_demo(user: User) -> bool:
    return bool(user.email) and (user.email.endswith(DEMO_SUFFIX) or user.email == "demo@nestmate.test")


def populate_for(db: Session, user: User) -> None:
    """Safe to call repeatedly: does nothing once the user has had sample likes."""
    if is_demo(user):
        return
    me = db.query(Profile).filter(Profile.user_id == user.id).first()
    if me is None:
        return
    demo_ids = db.query(User.id).filter(User.email.like("student%" + DEMO_SUFFIX))
    if db.query(Swipe.id).filter(Swipe.target_id == user.id, Swipe.swiper_id.in_(demo_ids)).first():
        return

    swiped = {t for (t,) in db.query(Swipe.target_id).filter(Swipe.swiper_id == user.id)}
    ranked = []
    for profile in db.query(Profile).filter(Profile.user_id.in_(demo_ids)):
        result = compatibility_service.compute(me, profile)
        if not result["excluded"] and profile.user_id not in swiped:
            ranked.append((result["score"], profile.user_id))
    ranked.sort(reverse=True)

    try:
        # Best matches become chats; the next ones like the user and wait in the deck.
        for i, (score, other) in enumerate(ranked[:CHATS + PENDING_LIKES]):
            db.add(Swipe(swiper_id=other, target_id=user.id, direction="like"))
            if i >= CHATS:
                continue
            db.add(Swipe(swiper_id=user.id, target_id=other, direction="like"))
            a, b = sorted((user.id, other))
            match = Match(user_a_id=a, user_b_id=b, compatibility_score=score, last_message_at=now_utc())
            db.add(match)
            db.flush()
            db.add(Message(match_id=match.id, sender_id=other, body=OPENERS[i % len(OPENERS)]))
        db.commit()
    except IntegrityError:  # another request populated this user at the same moment
        db.rollback()


def auto_reply(db: Session, match_id: int, recipient_id: int) -> None:
    recipient = db.get(User, recipient_id)
    if not recipient or not is_demo(recipient):
        return
    count = db.query(Message).filter(Message.match_id == match_id, Message.sender_id == recipient_id).count()
    db.add(Message(match_id=match_id, sender_id=recipient_id, body=REPLIES[count % len(REPLIES)]))
    db.commit()