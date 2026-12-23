"""Flats (a group of matched flatmates), rent-split calculator and roommate agreements."""
from decimal import Decimal
from typing import List

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequest, Conflict, Forbidden, NotFound
from app.core.money import money
from app.core.timeutils import now_utc
from app.models import Agreement, AgreementSignature, Flat, FlatMember, Listing, Match, User
from app.services import notification_service, trust_service


def _matched(db: Session, a: int, b: int) -> bool:
    x, y = sorted((a, b))
    return db.query(Match.id).filter(Match.user_a_id == x, Match.user_b_id == y, Match.is_active.is_(True)).first() is not None


def active_member(db: Session, flat_id: int, user_id: int) -> FlatMember | None:
    return db.query(FlatMember).filter(FlatMember.flat_id == flat_id, FlatMember.user_id == user_id, FlatMember.status == "active").first()


def get_flat_for_member(db: Session, flat_id: int, user: User, include_invited: bool = False) -> Flat:
    flat = db.get(Flat, flat_id)
    statuses = ["active", "invited"] if include_invited else ["active"]
    if not flat or not db.query(FlatMember.id).filter(FlatMember.flat_id == flat_id, FlatMember.user_id == user.id, FlatMember.status.in_(statuses)).first():
        raise NotFound("Flat not found")
    return flat


def flat_out(flat: Flat) -> dict:
    members = [{"user_id": m.user_id, "full_name": m.user.full_name, "role": m.role, "status": m.status, "room_weight": m.room_weight}
               for m in flat.members if m.status in ("active", "invited")]
    return {"id": flat.id, "name": flat.name, "created_by": flat.created_by, "listing_id": flat.listing_id, "city": flat.city,
            "address": flat.address, "created_at": flat.created_at, "members": members,
            **{k: (float(getattr(flat, k)) if getattr(flat, k) is not None else None) for k in ("monthly_rent", "monthly_utilities", "deposit")}}


def create_flat(db: Session, user: User, data) -> Flat:
    ids = list(dict.fromkeys(data.member_user_ids))
    if user.id in ids:
        ids.remove(user.id)
    for uid in ids:
        if trust_service.is_blocked(db, user.id, uid) or not _matched(db, user.id, uid):
            raise BadRequest(f"User {uid} is not one of your matches", code="not_matched")
    values = data.model_dump(exclude={"member_user_ids", "listing_id"})
    if data.listing_id is not None:
        listing = db.get(Listing, data.listing_id)
        if not listing:
            raise NotFound("Listing not found")
        values.setdefault("city", None)
        values["city"] = values["city"] or listing.city
        values["address"] = values["address"] or listing.address
        values["monthly_rent"] = values["monthly_rent"] or float(listing.total_rent)
        values["deposit"] = values["deposit"] if values["deposit"] is not None else float(listing.deposit or 0)
    flat = Flat(created_by=user.id, listing_id=data.listing_id, **values)
    db.add(flat)
    db.flush()
    db.add(FlatMember(flat_id=flat.id, user_id=user.id, role="owner", status="active", joined_at=now_utc()))
    for uid in ids:
        db.add(FlatMember(flat_id=flat.id, user_id=uid, status="invited"))
        notification_service.notify(db, uid, "flat_invite", "Flat invitation", f"{user.full_name} invited you to join '{flat.name}'.", {"flat_id": flat.id})
    db.commit()
    return flat


def list_flats(db: Session, user: User, include_invited: bool = True) -> list[Flat]:
    statuses = ["active", "invited"] if include_invited else ["active"]
    return (db.query(Flat).join(FlatMember, FlatMember.flat_id == Flat.id)
            .filter(FlatMember.user_id == user.id, FlatMember.status.in_(statuses)).order_by(Flat.id.desc()).all())


def update_flat(db: Session, user: User, flat_id: int, data) -> Flat:
    flat = get_flat_for_member(db, flat_id, user)
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(flat, key, value)
    db.commit()
    return flat


def invite(db: Session, user: User, flat_id: int, target_id: int) -> Flat:
    flat = get_flat_for_member(db, flat_id, user)
    if flat.created_by != user.id:
        raise Forbidden("Only the flat owner can invite people")
    if trust_service.is_blocked(db, user.id, target_id) or not _matched(db, user.id, target_id):
        raise BadRequest("You can only invite your matches", code="not_matched")
    member = db.query(FlatMember).filter(FlatMember.flat_id == flat_id, FlatMember.user_id == target_id).first()
    if member and member.status in ("active", "invited"):
        raise Conflict("This user is already part of the flat or invited", code="already_member")
    if member:
        member.status, member.left_at = "invited", None
    else:
        db.add(FlatMember(flat_id=flat_id, user_id=target_id, status="invited"))
    notification_service.notify(db, target_id, "flat_invite", "Flat invitation", f"{user.full_name} invited you to join '{flat.name}'.", {"flat_id": flat.id})
    db.commit()
    db.refresh(flat)
    return flat


def respond_invite(db: Session, user: User, flat_id: int, accept: bool) -> Flat:
    member = db.query(FlatMember).filter(FlatMember.flat_id == flat_id, FlatMember.user_id == user.id, FlatMember.status == "invited").first()
    if not member:
        raise NotFound("Invitation not found")
    member.status = "active" if accept else "declined"
    if accept:
        member.joined_at = now_utc()
        flat = db.get(Flat, flat_id)
        if flat.agreement:  # a new member changes who must sign
            flat.agreement.version += 1
    flat = db.get(Flat, flat_id)
    notification_service.notify(db, flat.created_by, "flat_invite", "Invitation " + ("accepted" if accept else "declined"),
                                f"{user.full_name} {'joined' if accept else 'declined'} '{flat.name}'.", {"flat_id": flat_id})
    db.commit()
    return flat


def leave(db: Session, user: User, flat_id: int) -> None:
    flat = get_flat_for_member(db, flat_id, user)
    member = active_member(db, flat_id, user.id)
    active = [m for m in flat.members if m.status == "active"]
    if flat.created_by == user.id and len(active) > 1:
        raise Conflict("Transfer is not supported; remove other members first or ask them to leave", code="owner_cannot_leave")
    member.status, member.left_at = "left", now_utc()
    db.commit()


def set_weight(db: Session, user: User, flat_id: int, target_id: int, weight: float) -> Flat:
    flat = get_flat_for_member(db, flat_id, user)
    if flat.created_by != user.id:
        raise Forbidden("Only the flat owner can set room weights")
    member = active_member(db, flat_id, target_id)
    if not member:
        raise NotFound("Member not found")
    member.room_weight = weight
    db.commit()
    return flat


# ---------------------------------------------------------------- rent split

def _distribute(total: Decimal, weights: List[Decimal]) -> List[Decimal]:
    """Split `total` proportionally to weights in whole cents using the largest-remainder method."""
    cents = int((total * 100).to_integral_value())
    weight_sum = sum(weights)
    raw = [Decimal(cents) * w / weight_sum for w in weights]
    floors = [int(r) for r in raw]
    remainder = cents - sum(floors)
    order = sorted(range(len(raw)), key=lambda i: raw[i] - floors[i], reverse=True)
    for i in order[:remainder]:
        floors[i] += 1
    return [Decimal(c) / 100 for c in floors]


def calculate_rent_split(rent, utilities, deposit, method, members) -> dict:
    rent_d, util_d, dep_d = money(rent), money(utilities), money(deposit)
    weights = [Decimal(str(m.weight)) if method == "weighted" else Decimal(1) for m in members]
    fixed = [money(m.fixed_amount) if m.fixed_amount is not None else None for m in members]
    fixed_total = sum((f for f in fixed if f is not None), Decimal(0))
    if fixed_total > rent_d:
        raise BadRequest("Fixed rent amounts exceed the total rent", code="invalid_split")
    free_idx = [i for i, f in enumerate(fixed) if f is None]
    if not free_idx and fixed_total != rent_d:
        raise BadRequest("Fixed rent amounts must add up to the total rent when everyone has a fixed amount", code="invalid_split")

    rent_shares = [Decimal(0)] * len(members)
    for i, f in enumerate(fixed):
        if f is not None:
            rent_shares[i] = f
    if free_idx:
        parts = _distribute(rent_d - fixed_total, [weights[i] for i in free_idx])
        for i, part in zip(free_idx, parts):
            rent_shares[i] = part
    util_shares = _distribute(util_d, weights) if util_d else [Decimal(0)] * len(members)
    dep_shares = _distribute(dep_d, weights) if dep_d else [Decimal(0)] * len(members)

    grand = rent_d + util_d
    shares = []
    for i, m in enumerate(members):
        monthly = rent_shares[i] + util_shares[i]
        shares.append({"name": m.name, "rent": float(rent_shares[i]), "utilities": float(util_shares[i]), "deposit": float(dep_shares[i]),
                       "total_monthly": float(monthly), "share_pct": float(round(monthly / grand * 100, 2)) if grand else 0.0})
    return {"method": method, "total_monthly": float(grand), "deposit_total": float(dep_d), "shares": shares}


def flat_rent_split(db: Session, user: User, flat_id: int, method: str, rent: float | None, utilities: float | None) -> dict:
    from app.schemas.flat import SplitMember
    flat = get_flat_for_member(db, flat_id, user)
    rent = rent if rent is not None else (float(flat.monthly_rent) if flat.monthly_rent is not None else None)
    if rent is None:
        raise BadRequest("Set monthly_rent on the flat or pass rent in the request", code="rent_missing")
    utilities = utilities if utilities is not None else float(flat.monthly_utilities or 0)
    members = [SplitMember(name=m.user.full_name if sum(1 for x in flat.members if x.status == 'active' and x.user.full_name == m.user.full_name) == 1
                           else f"{m.user.full_name} (#{m.user_id})", weight=m.room_weight)
               for m in flat.members if m.status == "active"]
    result = calculate_rent_split(rent, utilities, float(flat.deposit or 0), method, members)
    active = [m for m in flat.members if m.status == "active"]
    for share, member in zip(result["shares"], active):
        share["user_id"] = member.user_id
    return result


# ---------------------------------------------------------------- agreement

AGREEMENT_TEMPLATE = {
    "chores": [
        {"title": "Kitchen cleaning after cooking", "assigned_to_user_id": None, "frequency": "daily"},
        {"title": "Taking out the garbage", "assigned_to_user_id": None, "frequency": "rotating"},
        {"title": "Bathroom cleaning", "assigned_to_user_id": None, "frequency": "weekly"},
        {"title": "Common-area sweeping and mopping", "assigned_to_user_id": None, "frequency": "weekly"},
    ],
    "rules": [
        "Guests staying overnight are announced to everyone at least a day in advance.",
        "No smoking inside the flat.",
        "Shared groceries are bought from a common fund; personal items are labelled.",
        "Disagreements are raised politely and settled in a flat meeting before escalating.",
    ],
    "bills": [
        {"name": "Electricity", "split_method": "equal", "paid_by_user_id": None, "due_day": 10},
        {"name": "Wi-Fi", "split_method": "equal", "paid_by_user_id": None, "due_day": 5},
        {"name": "Cooking gas", "split_method": "equal", "paid_by_user_id": None, "due_day": 15},
    ],
    "quiet_hours": "23:00 - 07:00",
    "guest_policy": "Day guests are welcome; overnight guests for at most 3 nights a month with everyone's consent.",
    "notice_period_days": 30,
}


def get_agreement(db: Session, user: User, flat_id: int) -> Agreement:
    get_flat_for_member(db, flat_id, user)
    agreement = db.query(Agreement).filter(Agreement.flat_id == flat_id).first()
    if not agreement:
        raise NotFound("No agreement yet. Create one with PUT /flats/{id}/agreement", code="agreement_missing")
    return agreement


def agreement_out(db: Session, flat: Flat, agreement: Agreement) -> dict:
    active_ids = [m.user_id for m in flat.members if m.status == "active"]
    sigs = [s for s in agreement.signatures if s.version == agreement.version]
    signed_ids = {s.user_id for s in sigs}
    names = {m.user_id: m.user.full_name for m in flat.members}
    return {
        "id": agreement.id, "flat_id": flat.id, "version": agreement.version, "chores": agreement.chores, "rules": agreement.rules,
        "bills": agreement.bills, "quiet_hours": agreement.quiet_hours, "guest_policy": agreement.guest_policy,
        "notice_period_days": agreement.notice_period_days, "updated_at": agreement.updated_at,
        "signatures": [{"user_id": s.user_id, "full_name": names.get(s.user_id, ""), "signed_at": s.signed_at} for s in sigs],
        "pending_signatures": [uid for uid in active_ids if uid not in signed_ids],
        "is_fully_signed": all(uid in signed_ids for uid in active_ids),
    }


def upsert_agreement(db: Session, user: User, flat_id: int, data) -> Agreement:
    flat = get_flat_for_member(db, flat_id, user)
    members = {m.user_id for m in flat.members if m.status == "active"}
    payload = data.model_dump(mode="json")
    for chore in payload["chores"]:
        if chore["assigned_to_user_id"] is not None and chore["assigned_to_user_id"] not in members:
            raise BadRequest("A chore is assigned to someone who is not a flat member", code="invalid_member")
    for bill in payload["bills"]:
        if bill["paid_by_user_id"] is not None and bill["paid_by_user_id"] not in members:
            raise BadRequest("A bill is paid by someone who is not a flat member", code="invalid_member")
    agreement = db.query(Agreement).filter(Agreement.flat_id == flat_id).first()
    if agreement is None:
        agreement = Agreement(flat_id=flat_id)
        db.add(agreement)
    else:
        agreement.version += 1  # editing invalidates earlier signatures
    for key, value in payload.items():
        setattr(agreement, key, value)
    agreement.updated_by = user.id
    db.flush()
    for uid in members - {user.id}:
        notification_service.notify(db, uid, "agreement", "Roommate agreement updated", f"{user.full_name} updated the agreement for '{flat.name}'. Please review and sign.",
                                    {"flat_id": flat_id, "version": agreement.version})
    db.commit()
    return agreement


def sign_agreement(db: Session, user: User, flat_id: int) -> Agreement:
    agreement = get_agreement(db, user, flat_id)
    exists = db.query(AgreementSignature.id).filter(AgreementSignature.agreement_id == agreement.id, AgreementSignature.user_id == user.id,
                                                   AgreementSignature.version == agreement.version).first()
    if exists:
        raise Conflict("You have already signed this version", code="already_signed")
    db.add(AgreementSignature(agreement_id=agreement.id, user_id=user.id, version=agreement.version))
    db.commit()
    db.refresh(agreement)
    return agreement
