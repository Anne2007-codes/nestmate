from datetime import date, datetime
from typing import List, Optional

from sqlalchemy import JSON, Boolean, Date, Float, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime, utcnow


class TiffinProvider(Base, TimestampMixin):
    __tablename__ = "tiffin_providers"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    business_name: Mapped[str] = mapped_column(String(160))
    description: Mapped[Optional[str]] = mapped_column(Text)
    address: Mapped[Optional[str]] = mapped_column(String(255))
    city: Mapped[str] = mapped_column(String(80), index=True)
    latitude: Mapped[Optional[float]] = mapped_column(Float)
    longitude: Mapped[Optional[float]] = mapped_column(Float)
    service_areas: Mapped[list] = mapped_column(JSON, default=list)
    delivery_radius_km: Mapped[Optional[float]] = mapped_column(Float)
    fssai_license_number: Mapped[Optional[str]] = mapped_column(String(14))
    fssai_status: Mapped[str] = mapped_column(String(20), default="pending")
    fssai_verified_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    hygiene_badge: Mapped[bool] = mapped_column(Boolean, default=False)
    hygiene_note: Mapped[Optional[str]] = mapped_column(String(255))
    rating_avg: Mapped[float] = mapped_column(Float, default=0.0)
    rating_count: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    user: Mapped["User"] = relationship(back_populates="provider")
    plans: Mapped[List["TiffinPlan"]] = relationship(back_populates="provider", cascade="all, delete-orphan")


class TiffinPlan(Base, TimestampMixin):
    __tablename__ = "tiffin_plans"

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[int] = mapped_column(ForeignKey("tiffin_providers.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[Optional[str]] = mapped_column(Text)
    diet_types: Mapped[list] = mapped_column(JSON, default=list)
    meals_offered: Mapped[list] = mapped_column(JSON, default=list)
    days_options: Mapped[list] = mapped_column(JSON, default=lambda: [6, 7])
    price_per_meal: Mapped[float] = mapped_column(Numeric(10, 2))
    trial_price_per_meal: Mapped[Optional[float]] = mapped_column(Numeric(10, 2))
    guest_meal_price: Mapped[float] = mapped_column(Numeric(10, 2))
    group_discount_pct: Mapped[float] = mapped_column(Float, default=0.0)
    group_min_subscribers: Mapped[int] = mapped_column(Integer, default=3)
    cutoff_hours: Mapped[Optional[int]] = mapped_column(Integer)
    is_high_protein: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)

    provider: Mapped[TiffinProvider] = relationship(back_populates="plans")


class MenuItem(Base, TimestampMixin):
    __tablename__ = "menu_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[int] = mapped_column(ForeignKey("tiffin_providers.id", ondelete="CASCADE"), index=True)
    menu_date: Mapped[date] = mapped_column(Date, index=True)
    meal_type: Mapped[str] = mapped_column(String(10))
    diet_type: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[Optional[str]] = mapped_column(Text)
    protein_g: Mapped[Optional[int]] = mapped_column(Integer)
    calories: Mapped[Optional[int]] = mapped_column(Integer)
    allergens: Mapped[list] = mapped_column(JSON, default=list)
    is_festival: Mapped[bool] = mapped_column(Boolean, default=False)
    is_fasting: Mapped[bool] = mapped_column(Boolean, default=False)
    festival_name: Mapped[Optional[str]] = mapped_column(String(80))


class TiffinSubscription(Base, TimestampMixin):
    __tablename__ = "tiffin_subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("tiffin_plans.id"), index=True)
    flat_id: Mapped[Optional[int]] = mapped_column(ForeignKey("flats.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)
    diet: Mapped[str] = mapped_column(String(10))
    spice_level: Mapped[str] = mapped_column(String(10), default="medium")
    allergies: Mapped[list] = mapped_column(JSON, default=list)
    meals: Mapped[list] = mapped_column(JSON, default=list)
    days_per_week: Mapped[int] = mapped_column(Integer, default=6)
    start_date: Mapped[date] = mapped_column(Date)
    trial_ends_on: Mapped[Optional[date]] = mapped_column(Date)
    activated_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    delivery_address: Mapped[str] = mapped_column(String(255))
    building: Mapped[Optional[str]] = mapped_column(String(120), index=True)
    locality: Mapped[Optional[str]] = mapped_column(String(120), index=True)
    latitude: Mapped[Optional[float]] = mapped_column(Float)
    longitude: Mapped[Optional[float]] = mapped_column(Float)
    delivery_notes: Mapped[Optional[str]] = mapped_column(String(255))

    plan: Mapped[TiffinPlan] = relationship()
    user: Mapped["User"] = relationship()
    orders: Mapped[List["MealOrder"]] = relationship(back_populates="subscription", cascade="all, delete-orphan")
    pauses: Mapped[List["SubscriptionPause"]] = relationship(back_populates="subscription", cascade="all, delete-orphan")


class SubscriptionPause(Base):
    __tablename__ = "subscription_pauses"

    id: Mapped[int] = mapped_column(primary_key=True)
    subscription_id: Mapped[int] = mapped_column(ForeignKey("tiffin_subscriptions.id", ondelete="CASCADE"), index=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[Optional[date]] = mapped_column(Date)
    ended_early_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    subscription: Mapped[TiffinSubscription] = relationship(back_populates="pauses")


class MealOrder(Base, TimestampMixin):
    __tablename__ = "meal_orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    subscription_id: Mapped[int] = mapped_column(ForeignKey("tiffin_subscriptions.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider_id: Mapped[int] = mapped_column(ForeignKey("tiffin_providers.id"), index=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("tiffin_plans.id"))
    service_date: Mapped[date] = mapped_column(Date, index=True)
    meal_type: Mapped[str] = mapped_column(String(10))
    menu_item_id: Mapped[Optional[int]] = mapped_column(ForeignKey("menu_items.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), default="scheduled", index=True)
    unit_price: Mapped[float] = mapped_column(Numeric(10, 2))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    is_guest: Mapped[bool] = mapped_column(Boolean, default=False)
    is_trial: Mapped[bool] = mapped_column(Boolean, default=False)
    diet: Mapped[str] = mapped_column(String(10))
    spice_level: Mapped[str] = mapped_column(String(10))
    allergies: Mapped[list] = mapped_column(JSON, default=list)
    delivered_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)

    subscription: Mapped[TiffinSubscription] = relationship(back_populates="orders")
    menu_item: Mapped[Optional[MenuItem]] = relationship()
    events: Mapped[List["DeliveryEvent"]] = relationship(back_populates="order", cascade="all, delete-orphan", order_by="DeliveryEvent.id")


class DeliveryEvent(Base):
    __tablename__ = "delivery_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("meal_orders.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20))
    note: Mapped[Optional[str]] = mapped_column(String(255))
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    order: Mapped[MealOrder] = relationship(back_populates="events")


class ProviderReview(Base):
    __tablename__ = "provider_reviews"
    __table_args__ = (UniqueConstraint("provider_id", "user_id", name="uq_provider_review"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[int] = mapped_column(ForeignKey("tiffin_providers.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    rating: Mapped[int] = mapped_column(Integer)
    comment: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class RefundRequest(Base):
    __tablename__ = "refund_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("meal_orders.id", ondelete="CASCADE"), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider_id: Mapped[int] = mapped_column(ForeignKey("tiffin_providers.id"), index=True)
    reason: Mapped[str] = mapped_column(String(500))
    amount: Mapped[float] = mapped_column(Numeric(10, 2))
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    resolution_note: Mapped[Optional[str]] = mapped_column(String(500))
    resolved_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    resolved_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    order: Mapped[MealOrder] = relationship()
