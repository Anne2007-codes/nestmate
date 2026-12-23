"""Enumerations shared by models and schemas. Stored as plain strings in the database."""
from enum import Enum


class StrEnum(str, Enum):
    def __str__(self) -> str:
        return self.value


class Role(StrEnum):
    user = "user"
    provider = "provider"
    admin = "admin"


class RoomStatus(StrEnum):
    has_room = "has_room"
    needs_room = "needs_room"


class Gender(StrEnum):
    male = "male"
    female = "female"
    non_binary = "non_binary"
    other = "other"


class GenderPreference(StrEnum):
    any = "any"
    male = "male"
    female = "female"
    same_gender = "same_gender"


class Sleep(StrEnum):
    early_bird = "early_bird"
    night_owl = "night_owl"
    flexible = "flexible"


class Cleanliness(StrEnum):
    very_clean = "very_clean"
    average = "average"
    relaxed = "relaxed"


class Smoking(StrEnum):
    never = "never"
    outside_only = "outside_only"
    regularly = "regularly"


class Drinking(StrEnum):
    never = "never"
    socially = "socially"
    regularly = "regularly"


class Pets(StrEnum):
    no_pets = "no_pets"
    ok_with_pets = "ok_with_pets"
    has_pets = "has_pets"


class FoodHabit(StrEnum):
    veg = "veg"
    non_veg = "non_veg"
    jain = "jain"
    egg = "egg"


class Guests(StrEnum):
    rarely = "rarely"
    sometimes = "sometimes"
    often = "often"


class WorkMode(StrEnum):
    wfh = "wfh"
    office = "office"
    hybrid = "hybrid"


class TiffinInterest(StrEnum):
    none = "none"
    solo = "solo"
    shared = "shared"


class Dealbreaker(StrEnum):
    smoking = "smoking"
    drinking = "drinking"
    pets = "pets"
    non_veg = "non_veg"
    night_owl = "night_owl"
    messy = "messy"
    frequent_guests = "frequent_guests"


class SwipeDirection(StrEnum):
    like = "like"
    skip = "skip"


class RoomType(StrEnum):
    private = "private"
    shared = "shared"
    entire_flat = "entire_flat"


class Furnishing(StrEnum):
    furnished = "furnished"
    semi_furnished = "semi_furnished"
    unfurnished = "unfurnished"


class MeetupKind(StrEnum):
    video_call = "video_call"
    in_person = "in_person"


class MeetupStatus(StrEnum):
    proposed = "proposed"
    accepted = "accepted"
    declined = "declined"
    cancelled = "cancelled"


class MemberStatus(StrEnum):
    invited = "invited"
    active = "active"
    declined = "declined"
    left = "left"


class MealType(StrEnum):
    lunch = "lunch"
    dinner = "dinner"


class SpiceLevel(StrEnum):
    mild = "mild"
    medium = "medium"
    spicy = "spicy"


class SubscriptionStatus(StrEnum):
    trial = "trial"
    active = "active"
    paused = "paused"
    cancelled = "cancelled"
    expired = "expired"


class OrderStatus(StrEnum):
    scheduled = "scheduled"
    paused = "paused"
    skipped = "skipped"
    preparing = "preparing"
    out_for_delivery = "out_for_delivery"
    delivered = "delivered"
    not_delivered = "not_delivered"
    refunded = "refunded"
    cancelled = "cancelled"


BILLABLE_ORDER_STATUSES = {
    OrderStatus.scheduled.value, OrderStatus.preparing.value,
    OrderStatus.out_for_delivery.value, OrderStatus.delivered.value,
}


class InvoiceStatus(StrEnum):
    open = "open"
    paid = "paid"
    void = "void"


class PaymentStatus(StrEnum):
    created = "created"
    succeeded = "succeeded"
    failed = "failed"


class PaymentPurpose(StrEnum):
    invoice = "invoice"
    premium = "premium"


class RefundStatus(StrEnum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class ReportReason(StrEnum):
    fake_profile = "fake_profile"
    harassment = "harassment"
    unsafe_behaviour = "unsafe_behaviour"
    scam = "scam"
    spam = "spam"
    unhygienic_food = "unhygienic_food"
    other = "other"


class ReportStatus(StrEnum):
    open = "open"
    resolved = "resolved"
    dismissed = "dismissed"


class VerificationStatus(StrEnum):
    unverified = "unverified"
    pending = "pending"
    verified = "verified"
    rejected = "rejected"


class IdDocType(StrEnum):
    college_id = "college_id"
    government_id = "government_id"
    driving_license = "driving_license"
    passport = "passport"


class FssaiStatus(StrEnum):
    pending = "pending"
    verified = "verified"
    rejected = "rejected"
