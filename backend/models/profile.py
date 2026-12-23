from datetime import date, datetime
from typing import List, Optional

from sqlalchemy import JSON, Boolean, Date, Float, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime


class Profile(Base, TimestampMixin):
    __tablename__ = "profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True)
    bio: Mapped[Optional[str]] = mapped_column(Text)
    age: Mapped[Optional[int]] = mapped_column(Integer)
    gender: Mapped[str] = mapped_column(String(20))
    gender_preference: Mapped[str] = mapped_column(String(20), default="any")
    city: Mapped[str] = mapped_column(String(80), index=True)
    area: Mapped[Optional[str]] = mapped_column(String(120))
    occupation: Mapped[Optional[str]] = mapped_column(String(120))
    room_status: Mapped[str] = mapped_column(String(20), default="needs_room", index=True)
    budget_min: Mapped[Optional[float]] = mapped_column(Numeric(10, 2))
    budget_max: Mapped[Optional[float]] = mapped_column(Numeric(10, 2))
    move_in_date: Mapped[Optional[date]] = mapped_column(Date)

    sleep_schedule: Mapped[str] = mapped_column(String(20), default="flexible")
    cleanliness: Mapped[str] = mapped_column(String(20), default="average")
    smoking: Mapped[str] = mapped_column(String(20), default="never")
    drinking: Mapped[str] = mapped_column(String(20), default="never")
    pets: Mapped[str] = mapped_column(String(20), default="ok_with_pets")
    food_habit: Mapped[str] = mapped_column(String(20), default="veg")
    guests: Mapped[str] = mapped_column(String(20), default="sometimes")
    work_mode: Mapped[str] = mapped_column(String(20), default="office")
    dealbreakers: Mapped[list] = mapped_column(JSON, default=list)

    tiffin_interest: Mapped[str] = mapped_column(String(20), default="none")
    tiffin_plan_id: Mapped[Optional[int]] = mapped_column(ForeignKey("tiffin_plans.id", ondelete="SET NULL"))

    is_discoverable: Mapped[bool] = mapped_column(Boolean, default=True)
    boosted_until: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)

    user: Mapped["User"] = relationship(back_populates="profile")
