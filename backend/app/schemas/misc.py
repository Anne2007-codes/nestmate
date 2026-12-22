from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class NotificationOut(BaseModel):
    id: int
    type: str
    title: str
    body: str
    data: dict
    is_read: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class NotificationPage(BaseModel):
    items: List[NotificationOut]
    total: int
    unread: int


class PremiumStatus(BaseModel):
    is_premium: bool
    expires_at: Optional[datetime]
    price: float
    currency: str
    duration_days: int
    boost_active: bool
    boosted_until: Optional[datetime]
    benefits: List[str]


class ReportAction(BaseModel):
    action: str = Field(pattern="^(dismiss|warn_user|suspend_user|deactivate_listing|deactivate_provider)$")
    note: Optional[str] = Field(default=None, max_length=500)


class SuspendIn(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=255)


class DocReview(BaseModel):
    approve: bool
    reason: Optional[str] = Field(default=None, max_length=255)


class FssaiReview(BaseModel):
    approve: bool
    hygiene_badge: Optional[bool] = None
    note: Optional[str] = Field(default=None, max_length=255)
