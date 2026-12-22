from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import MealType, OrderStatus, FoodHabit, SpiceLevel
from app.schemas.common import ORMModel

Diet = FoodHabit  # veg, non_veg, jain, egg


class ProviderIn(BaseModel):
    business_name: str = Field(min_length=2, max_length=160)
    description: Optional[str] = Field(default=None, max_length=2000)
    address: Optional[str] = Field(default=None, max_length=255)
    city: str = Field(min_length=2, max_length=80)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    service_areas: List[str] = Field(default_factory=list, max_length=50)
    delivery_radius_km: Optional[float] = Field(default=None, gt=0, le=50)
    fssai_license_number: Optional[str] = Field(default=None, pattern=r"^\d{14}$", description="14-digit FSSAI licence number")

    @model_validator(mode="after")
    def _check(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together")
        if self.delivery_radius_km and self.latitude is None:
            raise ValueError("delivery_radius_km requires latitude and longitude")
        self.service_areas = list(dict.fromkeys(a.strip() for a in self.service_areas if a.strip()))
        return self


class ProviderOut(BaseModel):
    id: int
    business_name: str
    description: Optional[str]
    address: Optional[str]
    city: str
    latitude: Optional[float]
    longitude: Optional[float]
    service_areas: List[str]
    delivery_radius_km: Optional[float]
    fssai_license_number: Optional[str] = None
    fssai_verified: bool
    fssai_status: Optional[str] = None
    hygiene_badge: bool
    rating_avg: float
    rating_count: int
    is_active: bool


class PlanIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    diet_types: List[Diet] = Field(min_length=1)
    meals_offered: List[MealType] = Field(min_length=1)
    days_options: List[int] = Field(default_factory=lambda: [6, 7])
    price_per_meal: float = Field(gt=0, le=10_000)
    trial_price_per_meal: Optional[float] = Field(default=None, ge=0, le=10_000)
    guest_meal_price: float = Field(gt=0, le=10_000)
    group_discount_pct: float = Field(default=0, ge=0, le=50)
    group_min_subscribers: int = Field(default=3, ge=2, le=20)
    cutoff_hours: Optional[int] = Field(default=None, ge=0, le=48)
    is_high_protein: bool = False
    is_active: bool = True

    @field_validator("days_options")
    @classmethod
    def _days(cls, v):
        if not v or any(d not in (6, 7) for d in v):
            raise ValueError("days_options may only contain 6 and/or 7")
        return sorted(set(v))

    @field_validator("diet_types", "meals_offered")
    @classmethod
    def _unique(cls, v):
        return list(dict.fromkeys(v))


class PlanUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    price_per_meal: Optional[float] = Field(default=None, gt=0, le=10_000)
    trial_price_per_meal: Optional[float] = Field(default=None, ge=0, le=10_000)
    guest_meal_price: Optional[float] = Field(default=None, gt=0, le=10_000)
    group_discount_pct: Optional[float] = Field(default=None, ge=0, le=50)
    group_min_subscribers: Optional[int] = Field(default=None, ge=2, le=20)
    cutoff_hours: Optional[int] = Field(default=None, ge=0, le=48)
    is_high_protein: Optional[bool] = None
    is_active: Optional[bool] = None


class PlanOut(BaseModel):
    id: int
    provider_id: int
    provider_name: str = ""
    name: str
    description: Optional[str]
    diet_types: List[str]
    meals_offered: List[str]
    days_options: List[int]
    price_per_meal: float
    trial_price_per_meal: Optional[float]
    guest_meal_price: float
    group_discount_pct: float
    group_min_subscribers: int
    cutoff_hours: Optional[int]
    is_high_protein: bool
    is_active: bool
    monthly_estimate_one_meal_per_day: Optional[float] = None


class MenuItemIn(BaseModel):
    menu_date: date
    meal_type: MealType
    diet_type: Diet
    title: str = Field(min_length=2, max_length=160)
    description: Optional[str] = Field(default=None, max_length=1000)
    protein_g: Optional[int] = Field(default=None, ge=0, le=300)
    calories: Optional[int] = Field(default=None, ge=0, le=5000)
    allergens: List[str] = Field(default_factory=list, max_length=15)
    is_festival: bool = False
    is_fasting: bool = False
    festival_name: Optional[str] = Field(default=None, max_length=80)

    @field_validator("allergens")
    @classmethod
    def _norm(cls, v):
        return list(dict.fromkeys(a.strip().lower() for a in v if a.strip()))


class MenuBulkIn(BaseModel):
    items: List[MenuItemIn] = Field(min_length=1, max_length=200)


class MenuItemOut(BaseModel):
    id: int
    provider_id: int
    menu_date: date
    meal_type: str
    diet_type: str
    title: str
    description: Optional[str]
    protein_g: Optional[int]
    calories: Optional[int]
    allergens: List[str]
    is_festival: bool
    is_fasting: bool
    festival_name: Optional[str]


class MenuResult(BaseModel):
    items: List[MenuItemOut]
    festival_items_locked: int = 0


class SubscriptionIn(BaseModel):
    plan_id: int
    flat_id: Optional[int] = None
    diet: Diet
    spice_level: SpiceLevel = SpiceLevel.medium
    allergies: List[str] = Field(default_factory=list, max_length=15)
    meals: List[MealType] = Field(min_length=1, max_length=2)
    days_per_week: int = Field(default=6)
    start_date: date
    start_with_trial: bool = False
    delivery_address: str = Field(min_length=5, max_length=255)
    building: Optional[str] = Field(default=None, max_length=120)
    locality: Optional[str] = Field(default=None, max_length=120)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    delivery_notes: Optional[str] = Field(default=None, max_length=255)

    @field_validator("days_per_week")
    @classmethod
    def _days(cls, v):
        if v not in (6, 7):
            raise ValueError("days_per_week must be 6 or 7")
        return v

    @field_validator("allergies")
    @classmethod
    def _norm(cls, v):
        return list(dict.fromkeys(a.strip().lower() for a in v if a.strip()))

    @field_validator("meals")
    @classmethod
    def _uniq(cls, v):
        return list(dict.fromkeys(v))


class SubscriptionUpdate(BaseModel):
    spice_level: Optional[SpiceLevel] = None
    allergies: Optional[List[str]] = Field(default=None, max_length=15)
    delivery_address: Optional[str] = Field(default=None, min_length=5, max_length=255)
    building: Optional[str] = Field(default=None, max_length=120)
    locality: Optional[str] = Field(default=None, max_length=120)
    delivery_notes: Optional[str] = Field(default=None, max_length=255)


class SubscriptionOut(BaseModel):
    id: int
    user_id: int
    plan_id: int
    plan_name: str
    provider_id: int
    provider_name: str
    flat_id: Optional[int]
    status: str
    diet: str
    spice_level: str
    allergies: List[str]
    meals: List[str]
    days_per_week: int
    start_date: date
    trial_ends_on: Optional[date]
    delivery_address: str
    building: Optional[str]
    locality: Optional[str]
    delivery_notes: Optional[str]
    paused_now: bool
    pauses: List[dict]
    created_at: datetime


class PauseIn(BaseModel):
    start_date: date
    end_date: Optional[date] = None

    @model_validator(mode="after")
    def _check(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date cannot be before start_date")
        return self


class ResumeIn(BaseModel):
    resume_from: Optional[date] = None


class ChangeResult(BaseModel):
    applied_orders: int
    locked_orders: List[dict]
    message: str
    subscription: SubscriptionOut


class OrderOut(BaseModel):
    id: int
    subscription_id: int
    provider_id: int
    service_date: date
    meal_type: str
    status: str
    unit_price: float
    quantity: int
    is_guest: bool
    is_trial: bool
    diet: str
    spice_level: str
    allergies: List[str]
    menu_item: Optional[MenuItemOut]
    cutoff_at: datetime
    can_modify: bool
    delivered_at: Optional[datetime]
    refund_status: Optional[str] = None


class SwapIn(BaseModel):
    menu_item_id: int


class GuestMealIn(BaseModel):
    subscription_id: int
    service_date: date
    meal_type: MealType
    diet: Diet
    quantity: int = Field(default=1, ge=1, le=5)


class DeliveryEventOut(BaseModel):
    status: str
    note: Optional[str]
    created_at: datetime


class TrackingOut(BaseModel):
    order_id: int
    status: str
    service_date: date
    meal_type: str
    scheduled_for: datetime
    delivered_at: Optional[datetime]
    events: List[DeliveryEventOut]


class RefundIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class RefundResolve(BaseModel):
    approve: bool
    note: Optional[str] = Field(default=None, max_length=500)


class RefundOut(BaseModel):
    id: int
    order_id: int
    user_id: int
    provider_id: int
    reason: str
    amount: float
    status: str
    resolution_note: Optional[str]
    created_at: datetime
    resolved_at: Optional[datetime]
    service_date: Optional[date] = None
    meal_type: Optional[str] = None


class OrderStatusUpdate(BaseModel):
    order_ids: List[int] = Field(min_length=1, max_length=500)
    status: OrderStatus
    note: Optional[str] = Field(default=None, max_length=255)

    @field_validator("status")
    @classmethod
    def _allowed(cls, v):
        if v not in (OrderStatus.preparing, OrderStatus.out_for_delivery, OrderStatus.delivered, OrderStatus.not_delivered):
            raise ValueError("status must be preparing, out_for_delivery, delivered or not_delivered")
        return v


class ProviderReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: Optional[str] = Field(default=None, max_length=1000)


class FlatTiffinInvite(BaseModel):
    plan_id: int
