from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, Field, model_validator

from app.models.enums import Furnishing, GenderPreference, RoomType
from app.schemas.common import ORMModel
from app.schemas.profile import Photo


class ListingIn(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    description: Optional[str] = Field(default=None, max_length=3000)
    city: str = Field(min_length=2, max_length=80)
    area: Optional[str] = Field(default=None, max_length=120)
    address: Optional[str] = Field(default=None, max_length=255)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    room_type: RoomType
    furnishing: Furnishing
    total_rent: float = Field(gt=0, le=10_000_000)
    rent_per_person: float = Field(gt=0, le=10_000_000)
    deposit: float = Field(default=0, ge=0, le=100_000_000)
    amenities: List[str] = Field(default_factory=list, max_length=30)
    available_from: Optional[date] = None
    vacancies: int = Field(default=1, ge=1, le=20)
    gender_preference: GenderPreference = GenderPreference.any
    tiffin_included: bool = False
    tiffin_provider_id: Optional[int] = None

    @model_validator(mode="after")
    def _check(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together")
        if self.rent_per_person > self.total_rent:
            raise ValueError("rent_per_person cannot exceed total_rent")
        self.amenities = [a.strip().lower() for a in self.amenities if a.strip()][:30]
        return self


class ListingUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=160)
    description: Optional[str] = Field(default=None, max_length=3000)
    area: Optional[str] = Field(default=None, max_length=120)
    address: Optional[str] = Field(default=None, max_length=255)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    room_type: Optional[RoomType] = None
    furnishing: Optional[Furnishing] = None
    total_rent: Optional[float] = Field(default=None, gt=0)
    rent_per_person: Optional[float] = Field(default=None, gt=0)
    deposit: Optional[float] = Field(default=None, ge=0)
    amenities: Optional[List[str]] = None
    available_from: Optional[date] = None
    vacancies: Optional[int] = Field(default=None, ge=1, le=20)
    gender_preference: Optional[GenderPreference] = None
    tiffin_included: Optional[bool] = None
    tiffin_provider_id: Optional[int] = None
    status: Optional[str] = Field(default=None, pattern="^(active|closed)$")


class ListingOut(ORMModel):
    id: int
    owner_id: int
    owner_name: str = ""
    owner_verified: bool = False
    title: str
    description: Optional[str]
    city: str
    area: Optional[str]
    address: Optional[str]
    latitude: Optional[float]
    longitude: Optional[float]
    room_type: str
    furnishing: str
    total_rent: float
    rent_per_person: float
    deposit: float
    amenities: List[str]
    available_from: Optional[date]
    vacancies: int
    gender_preference: str
    tiffin_included: bool
    tiffin_provider_id: Optional[int]
    status: str
    photos: List[Photo] = []
    is_favorite: bool = False
    distance_km: Optional[float] = None
    created_at: datetime


class ListingPage(BaseModel):
    items: List[ListingOut]
    total: int
    limit: int
    offset: int


class MapMarker(BaseModel):
    id: int
    title: str
    latitude: float
    longitude: float
    rent_per_person: float
    room_type: str
    tiffin_included: bool
    thumbnail: Optional[str]
