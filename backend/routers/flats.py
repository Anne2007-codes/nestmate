from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models import User
from app.schemas.common import Message
from app.schemas.flat import (
    AgreementIn, AgreementOut, FlatIn, FlatOut, FlatUpdate, InviteIn, MemberWeightIn, RentSplitIn, RentSplitOut,
)
from app.schemas.tiffin import FlatTiffinInvite
from app.services import flat_service, subscription_service

router = APIRouter(tags=["Flats, rent split & agreement"])


@router.post("/flats", response_model=FlatOut, status_code=201, summary="Create a flat with matched flatmates")
def create(body: FlatIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return flat_service.flat_out(flat_service.create_flat(db, user, body))


@router.get("/flats", response_model=List[FlatOut])
def my_flats(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [flat_service.flat_out(f) for f in flat_service.list_flats(db, user)]


@router.get("/flats/{flat_id}", response_model=FlatOut)
def get_flat(flat_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return flat_service.flat_out(flat_service.get_flat_for_member(db, flat_id, user, include_invited=True))


@router.patch("/flats/{flat_id}", response_model=FlatOut)
def update(flat_id: int, body: FlatUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return flat_service.flat_out(flat_service.update_flat(db, user, flat_id, body))


@router.post("/flats/{flat_id}/invite", response_model=FlatOut)
def invite(flat_id: int, body: InviteIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return flat_service.flat_out(flat_service.invite(db, user, flat_id, body.user_id))


@router.post("/flats/{flat_id}/accept", response_model=FlatOut)
def accept(flat_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return flat_service.flat_out(flat_service.respond_invite(db, user, flat_id, True))


@router.post("/flats/{flat_id}/decline", response_model=FlatOut)
def decline(flat_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return flat_service.flat_out(flat_service.respond_invite(db, user, flat_id, False))


@router.post("/flats/{flat_id}/leave", response_model=Message)
def leave(flat_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    flat_service.leave(db, user, flat_id)
    return {"message": "You left the flat"}


@router.put("/flats/{flat_id}/members/{member_id}/weight", response_model=FlatOut, summary="Room weight used by weighted rent splits")
def weight(flat_id: int, member_id: int, body: MemberWeightIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return flat_service.flat_out(flat_service.set_weight(db, user, flat_id, member_id, body.room_weight))


@router.get("/flats/{flat_id}/rent-split", response_model=RentSplitOut, summary="Split the flat's rent/utilities between its members")
def flat_split(flat_id: int, method: str = Query("equal", pattern="^(equal|weighted)$"), rent: Optional[float] = Query(None, ge=0),
               utilities: Optional[float] = Query(None, ge=0), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return flat_service.flat_rent_split(db, user, flat_id, method, rent, utilities)


@router.post("/tools/rent-split", response_model=RentSplitOut, summary="Stand-alone rent-split calculator (no account data needed)")
def calculator(body: RentSplitIn):
    return flat_service.calculate_rent_split(body.rent, body.utilities, body.deposit, body.method, body.members)


@router.get("/tools/agreement-template", summary="Roommate agreement template (chores, rules, bills)")
def template():
    return flat_service.AGREEMENT_TEMPLATE


def _agreement(db: Session, user: User, flat_id: int, agreement) -> dict:
    return flat_service.agreement_out(db, flat_service.get_flat_for_member(db, flat_id, user), agreement)


@router.get("/flats/{flat_id}/agreement", response_model=AgreementOut)
def get_agreement(flat_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _agreement(db, user, flat_id, flat_service.get_agreement(db, user, flat_id))


@router.put("/flats/{flat_id}/agreement", response_model=AgreementOut, summary="Create/update the agreement (editing resets signatures)")
def put_agreement(flat_id: int, body: AgreementIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _agreement(db, user, flat_id, flat_service.upsert_agreement(db, user, flat_id, body))


@router.post("/flats/{flat_id}/agreement/sign", response_model=AgreementOut)
def sign(flat_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _agreement(db, user, flat_id, flat_service.sign_agreement(db, user, flat_id))


@router.get("/flats/{flat_id}/tiffin", summary="Who in the flat takes tiffin, each person's own cost and group discount status")
def flat_tiffin(flat_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return subscription_service.flat_tiffin_summary(db, user, flat_id)


@router.post("/flats/{flat_id}/tiffin/invite", response_model=Message, summary="Suggest a tiffin plan to your flatmates")
def flat_tiffin_invite(flat_id: int, body: FlatTiffinInvite, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    count = subscription_service.invite_flat_to_plan(db, user, flat_id, body.plan_id)
    return {"message": f"Invitation sent to {count} flatmate(s)"}
