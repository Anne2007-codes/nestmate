from datetime import date, datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, Date, Float, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime, utcnow


class Listing(Base, TimestampMixin):
    __tablename__ = "listings"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[Optional[str]] = mapped_column(Text)
    city: Mapped[str] = mapped_column(String(80), index=True)
    area: Mapped[Optional[str]] = mapped_column(String(120), index=True)
    address: Mapped[Optional[str]] = mapped_column(String(255))
    latitude: Mapped[Optional[float]] = mapped_column(Float, index=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, index=True)
    room_type: Mapped[str] = mapped_column(String(20), index=True)
    furnishing: Mapped[str] = mapped_column(String(20), index=True)
    total_rent: Mapped[float] = mapped_column(Numeric(10, 2))
    rent_per_person: Mapped[float] = mapped_column(Numeric(10, 2), index=True)
    deposit: Mapped[float] = mapped_column(Numeric(10, 2), default=0)
    amenities: Mapped[list] = mapped_column(JSON, default=list)
    available_from: Mapped[Optional[date]] = mapped_column(Date)
    vacancies: Mapped[int] = mapped_column(Integer, default=1)
    gender_preference: Mapped[str] = mapped_column(String(20), default="any")
    tiffin_included: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    tiffin_provider_id: Mapped[Optional[int]] = mapped_column(ForeignKey("tiffin_providers.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)

    owner: Mapped["User"] = relationship()


class Favorite(Base):
    __tablename__ = "favorites"
    __table_args__ = (UniqueConstraint("user_id", "listing_id", name="uq_favorite"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
