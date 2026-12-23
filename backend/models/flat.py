from datetime import datetime
from typing import List, Optional

from sqlalchemy import JSON, Float, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime, utcnow


class Flat(Base, TimestampMixin):
    __tablename__ = "flats"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    listing_id: Mapped[Optional[int]] = mapped_column(ForeignKey("listings.id", ondelete="SET NULL"))
    city: Mapped[Optional[str]] = mapped_column(String(80))
    address: Mapped[Optional[str]] = mapped_column(String(255))
    monthly_rent: Mapped[Optional[float]] = mapped_column(Numeric(10, 2))
    monthly_utilities: Mapped[Optional[float]] = mapped_column(Numeric(10, 2))
    deposit: Mapped[Optional[float]] = mapped_column(Numeric(10, 2))

    members: Mapped[List["FlatMember"]] = relationship(back_populates="flat", cascade="all, delete-orphan")
    agreement: Mapped[Optional["Agreement"]] = relationship(back_populates="flat", uselist=False, cascade="all, delete-orphan")


class FlatMember(Base):
    __tablename__ = "flat_members"
    __table_args__ = (UniqueConstraint("flat_id", "user_id", name="uq_flat_member"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    flat_id: Mapped[int] = mapped_column(ForeignKey("flats.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20), default="member")
    status: Mapped[str] = mapped_column(String(20), default="invited")
    room_weight: Mapped[float] = mapped_column(Float, default=1.0)
    joined_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    left_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    flat: Mapped[Flat] = relationship(back_populates="members")
    user: Mapped["User"] = relationship()


class Agreement(Base, TimestampMixin):
    __tablename__ = "agreements"

    id: Mapped[int] = mapped_column(primary_key=True)
    flat_id: Mapped[int] = mapped_column(ForeignKey("flats.id", ondelete="CASCADE"), unique=True)
    chores: Mapped[list] = mapped_column(JSON, default=list)
    rules: Mapped[list] = mapped_column(JSON, default=list)
    bills: Mapped[list] = mapped_column(JSON, default=list)
    quiet_hours: Mapped[Optional[str]] = mapped_column(String(120))
    guest_policy: Mapped[Optional[str]] = mapped_column(Text)
    notice_period_days: Mapped[int] = mapped_column(Integer, default=30)
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))

    flat: Mapped[Flat] = relationship(back_populates="agreement")
    signatures: Mapped[List["AgreementSignature"]] = relationship(back_populates="agreement", cascade="all, delete-orphan")


class AgreementSignature(Base):
    __tablename__ = "agreement_signatures"
    __table_args__ = (UniqueConstraint("agreement_id", "user_id", "version", name="uq_signature"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    agreement_id: Mapped[int] = mapped_column(ForeignKey("agreements.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    signed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    agreement: Mapped[Agreement] = relationship(back_populates="signatures")
