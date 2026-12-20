from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import (
    Cleanliness, Dealbreaker, Drinking, FoodHabit, Gender, GenderPreference, Guests, Pets, RoomStatus,
    Sleep, Smoking, TiffinInterest, WorkMode,
)
from app.schemas.common import ORMModel


class ProfileIn(BaseModel):
    bio: Optional[str] = Field(default=None, max_length=1000)
    age: int = Field(ge=18, le=80)
    gender: Gender
    gender_preference: GenderPreference = GenderPreference.any
    city: str = Field(min_length=2, max_length=80)
    area: Optional[str] = Field(default=None, max_length=120)
    occupation: Optional[str] = Field(default=None, max_length=120)
    room_status: RoomStatus = RoomStatus.needs_room
    budget_min: Optional[float] = Field(default=None, ge=0, le=10_000_000)
    budget_max: Optional[float] = Field(default=None, ge=0, le=10_000_000)
    move_in_date: Optional[date] = None
    sleep_schedule: Sleep = Sleep.flexible
    cleanliness: Cleanliness = Cleanliness.average
    smoking: Smoking = Smoking.never
    drinking: Drinking = Drinking.never
    pets: Pets = Pets.ok_with_pets
    food_habit: FoodHabit = FoodHabit.veg
    guests: Guests = Guests.sometimes
    work_mode: WorkMode = WorkMode.office
    dealbreakers: List[Dealbreaker] = Field(default_factory=list, max_length=7)
    tiffin_interest: TiffinInterest = TiffinInterest.none
    tiffin_plan_id: Optional[int] = None
    is_discoverable: bool = True

    @model_validator(mode="after")
    def _check(self):
        if self.budget_min is not None and self.budget_max is not None and self.budget_min > self.budget_max:
            raise ValueError("budget_min cannot exceed budget_max")
        if self.tiffin_interest == TiffinInterest.none and self.tiffin_plan_id is not None:
            raise ValueError("tiffin_plan_id requires tiffin_interest of solo or shared")
        self.dealbreakers = list(dict.fromkeys(self.dealbreakers))
        return self

    @field_validator("city", "area", "occupation", "bio")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v


class Photo(BaseModel):
    id: int
    url: str


class ProfileOut(ORMModel):
    id: int
    user_id: int
    bio: Optional[str]
    age: Optional[int]
    gender: str
    gender_preference: str
    city: str
    area: Optional[str]
    occupation: Optional[str]
    room_status: str
    budget_min: Optional[float]
    budget_max: Optional[float]
    move_in_date: Optional[date]
    sleep_schedule: str
    cleanliness: str
    smoking: str
    drinking: str
    pets: str
    food_habit: str
    guests: str
    work_mode: str
    dealbreakers: List[str]
    tiffin_interest: str
    tiffin_plan_id: Optional[int]
    is_discoverable: bool
    boosted_until: Optional[datetime]
    photos: List[Photo] = []


class CompatibilityOut(BaseModel):
    score: Optional[int]
    excluded: bool
    reasons: List[str]
    breakdown: dict
    tiffin_boost: int


class ListingBrief(BaseModel):
    id: int
    title: str
    area: Optional[str]
    rent_per_person: float
    room_type: str
    furnishing: str
    tiffin_included: bool


class ProfileCard(BaseModel):
    user_id: int
    full_name: str
    age: Optional[int]
    gender: str
    city: str
    area: Optional[str]
    occupation: Optional[str]
    bio: Optional[str]
    room_status: str
    budget_min: Optional[float]
    budget_max: Optional[float]
    move_in_date: Optional[date]
    tags: dict
    dealbreakers: List[str]
    tiffin_interest: str
    is_verified: bool
    rating_avg: Optional[float]
    rating_count: int
    photos: List[Photo]
    listing: Optional[ListingBrief] = None
    compatibility: Optional[CompatibilityOut] = None
    is_boosted: bool = False
