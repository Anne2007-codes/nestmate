from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, model_validator


class FlatIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    listing_id: Optional[int] = None
    city: Optional[str] = Field(default=None, max_length=80)
    address: Optional[str] = Field(default=None, max_length=255)
    monthly_rent: Optional[float] = Field(default=None, gt=0)
    monthly_utilities: Optional[float] = Field(default=None, ge=0)
    deposit: Optional[float] = Field(default=None, ge=0)
    member_user_ids: List[int] = Field(default_factory=list, max_length=10, description="Matched users to invite")


class FlatUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    address: Optional[str] = Field(default=None, max_length=255)
    monthly_rent: Optional[float] = Field(default=None, gt=0)
    monthly_utilities: Optional[float] = Field(default=None, ge=0)
    deposit: Optional[float] = Field(default=None, ge=0)


class InviteIn(BaseModel):
    user_id: int


class MemberWeightIn(BaseModel):
    room_weight: float = Field(gt=0, le=10)


class MemberOut(BaseModel):
    user_id: int
    full_name: str
    role: str
    status: str
    room_weight: float


class FlatOut(BaseModel):
    id: int
    name: str
    created_by: int
    listing_id: Optional[int]
    city: Optional[str]
    address: Optional[str]
    monthly_rent: Optional[float]
    monthly_utilities: Optional[float]
    deposit: Optional[float]
    members: List[MemberOut]
    created_at: datetime


class SplitMember(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    weight: float = Field(default=1.0, gt=0, le=100)
    fixed_amount: Optional[float] = Field(default=None, ge=0)


class RentSplitIn(BaseModel):
    rent: float = Field(ge=0, le=100_000_000)
    utilities: float = Field(default=0, ge=0, le=100_000_000)
    deposit: float = Field(default=0, ge=0, le=100_000_000)
    method: str = Field(default="equal", pattern="^(equal|weighted)$")
    members: List[SplitMember] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def _check(self):
        names = [m.name.strip().lower() for m in self.members]
        if len(set(names)) != len(names):
            raise ValueError("Member names must be unique")
        return self


class RentSplitShare(BaseModel):
    name: str
    rent: float
    utilities: float
    deposit: float
    total_monthly: float
    share_pct: float


class RentSplitOut(BaseModel):
    method: str
    total_monthly: float
    deposit_total: float
    shares: List[RentSplitShare]


class Chore(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    assigned_to_user_id: Optional[int] = None
    frequency: str = Field(default="weekly", pattern="^(daily|weekly|biweekly|monthly|rotating)$")


class BillRule(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    split_method: str = Field(default="equal", pattern="^(equal|weighted|by_usage|paid_by_owner)$")
    paid_by_user_id: Optional[int] = None
    due_day: Optional[int] = Field(default=None, ge=1, le=31)


class AgreementIn(BaseModel):
    chores: List[Chore] = Field(default_factory=list, max_length=30)
    rules: List[str] = Field(default_factory=list, max_length=30)
    bills: List[BillRule] = Field(default_factory=list, max_length=20)
    quiet_hours: Optional[str] = Field(default=None, max_length=120)
    guest_policy: Optional[str] = Field(default=None, max_length=1000)
    notice_period_days: int = Field(default=30, ge=0, le=180)


class SignatureOut(BaseModel):
    user_id: int
    full_name: str
    signed_at: datetime


class AgreementOut(BaseModel):
    id: int
    flat_id: int
    version: int
    chores: List[dict]
    rules: List[str]
    bills: List[dict]
    quiet_hours: Optional[str]
    guest_policy: Optional[str]
    notice_period_days: int
    signatures: List[SignatureOut]
    pending_signatures: List[int]
    is_fully_signed: bool
    updated_at: datetime
