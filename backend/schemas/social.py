from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from app.models.enums import (
    Cleanliness, Furnishing, MeetupKind, ReportReason, RoomStatus, RoomType, SwipeDirection,
)
from app.schemas.profile import ProfileCard


class SwipeIn(BaseModel):
    target_user_id: int
    direction: SwipeDirection


class SwipeQuota(BaseModel):
    unlimited: bool
    limit: Optional[int]
    used: int
    remaining: Optional[int]


class SwipeResult(BaseModel):
    matched: bool
    match_id: Optional[int]
    swipe_quota: SwipeQuota


class DiscoveryPage(BaseModel):
    items: List[ProfileCard]
    total: int
    limit: int
    offset: int
    swipe_quota: SwipeQuota


class LikesPage(BaseModel):
    items: List[ProfileCard]
    total: int
    limit: int
    offset: int


class OtherUser(BaseModel):
    user_id: int
    full_name: str
    is_verified: bool
    photo: Optional[str]
    city: Optional[str]


class LastMessage(BaseModel):
    body: str
    sender_id: int
    created_at: datetime


class PhoneConsentState(BaseModel):
    you: bool
    them: bool
    shared: bool


class MatchOut(BaseModel):
    id: int
    other_user: OtherUser
    compatibility_score: Optional[int]
    created_at: datetime
    is_active: bool
    last_message: Optional[LastMessage]
    unread_count: int
    phone_consent: PhoneConsentState


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class MessageOut(BaseModel):
    id: int
    match_id: int
    sender_id: int
    body: str
    created_at: datetime
    read_at: Optional[datetime]


class PhoneConsentIn(BaseModel):
    consent: bool


class ContactInfo(BaseModel):
    you_consented: bool
    they_consented: bool
    phone_shared: bool
    phone: Optional[str]


class MeetupIn(BaseModel):
    kind: MeetupKind
    scheduled_at: datetime
    location_or_link: Optional[str] = Field(default=None, max_length=500)
    notes: Optional[str] = Field(default=None, max_length=500)


class MeetupRespond(BaseModel):
    action: str = Field(pattern="^(accept|decline|cancel)$")


class MeetupOut(BaseModel):
    id: int
    match_id: int
    proposer_id: int
    kind: str
    scheduled_at: datetime
    location_or_link: Optional[str]
    notes: Optional[str]
    status: str


class BlockIn(BaseModel):
    user_id: int


class BlockOut(BaseModel):
    user_id: int
    full_name: str
    blocked_at: datetime


class ReportIn(BaseModel):
    target_user_id: Optional[int] = None
    listing_id: Optional[int] = None
    provider_id: Optional[int] = None
    reason: ReportReason
    details: Optional[str] = Field(default=None, max_length=2000)


class ReportOut(BaseModel):
    id: int
    reporter_id: int
    target_user_id: Optional[int]
    listing_id: Optional[int]
    provider_id: Optional[int]
    reason: str
    details: Optional[str]
    status: str
    resolution_note: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: Optional[str] = Field(default=None, max_length=1000)


class ReviewOut(BaseModel):
    id: int
    reviewer_id: int
    reviewer_name: str
    rating: int
    comment: Optional[str]
    created_at: datetime


class ReviewPage(BaseModel):
    items: List[ReviewOut]
    total: int
    average_rating: Optional[float]
