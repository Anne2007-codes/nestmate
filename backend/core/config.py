"""Application settings loaded from environment variables / .env."""
from functools import lru_cache
from typing import List

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_DEFAULT_KEY = "change-this-to-a-long-random-string-at-least-32-chars"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "Nestmate API"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"
    TIMEZONE: str = "Asia/Kolkata"
    DEMO_MODE: bool = True  # sample data for visitors; set DEMO_MODE=false for real launch

    DATABASE_URL: str = "sqlite:///./nestmate.db"

    SECRET_KEY: str = INSECURE_DEFAULT_KEY
    ACCESS_TOKEN_MINUTES: int = 30
    REFRESH_TOKEN_DAYS: int = 30
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:5173"
    ADMIN_EMAILS: str = ""

    OTP_LENGTH: int = 6
    OTP_TTL_MINUTES: int = 10
    OTP_COOLDOWN_SECONDS: int = 30
    OTP_MAX_ATTEMPTS: int = 5
    OTP_MAX_PER_HOUR: int = 6
    DEFAULT_COUNTRY_CODE: str = "+91"
    OTP_DELIVERY: str = "console"
    EXPOSE_OTP_IN_RESPONSE: bool = False

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "no-reply@nestmate.example"
    SMTP_USE_TLS: bool = True

    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_FROM_NUMBER: str = ""

    COLLEGE_EMAIL_SUFFIXES: str = ".edu,.ac.in,.edu.in,.ac.uk"

    STORAGE_DIR: str = "./storage"
    MEDIA_URL_PATH: str = "/media"
    MAX_UPLOAD_MB: int = 5
    MAX_PROFILE_PHOTOS: int = 6
    MAX_LISTING_PHOTOS: int = 10

    FREE_DAILY_SWIPES: int = 50
    BOOST_HOURS: int = 24
    PREMIUM_PRICE_MONTHLY: float = 199.00
    PREMIUM_DURATION_DAYS: int = 30
    CURRENCY: str = "INR"

    TIFFIN_CUTOFF_HOURS: int = 6
    LUNCH_TIME: str = "13:00"
    DINNER_TIME: str = "20:00"
    ORDER_HORIZON_DAYS: int = 14
    TRIAL_DAYS: int = 3
    SCHEDULER_ENABLED: bool = True
    SCHEDULER_INTERVAL_MINUTES: int = 30

    PAYMENT_PROVIDER: str = "manual"
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""

    FCM_PROJECT_ID: str = ""
    FCM_SERVICE_ACCOUNT_FILE: str = ""

    @model_validator(mode="after")
    def _validate(self) -> "Settings":
        if self.ENVIRONMENT == "production":
            if self.SECRET_KEY == INSECURE_DEFAULT_KEY or len(self.SECRET_KEY) < 32:
                raise ValueError("SECRET_KEY must be set to a random string of 32+ characters in production")
            if self.EXPOSE_OTP_IN_RESPONSE:
                raise ValueError("EXPOSE_OTP_IN_RESPONSE must be false in production")
        if self.OTP_DELIVERY not in {"console", "smtp", "twilio"}:
            raise ValueError("OTP_DELIVERY must be one of console, smtp, twilio")
        if self.PAYMENT_PROVIDER not in {"manual", "razorpay"}:
            raise ValueError("PAYMENT_PROVIDER must be manual or razorpay")
        if self.PAYMENT_PROVIDER == "razorpay" and not (self.RAZORPAY_KEY_ID and self.RAZORPAY_KEY_SECRET):
            raise ValueError("RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET are required when PAYMENT_PROVIDER=razorpay")
        return self

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def admin_emails_list(self) -> List[str]:
        return [e.strip().lower() for e in self.ADMIN_EMAILS.split(",") if e.strip()]

    @property
    def college_suffixes(self) -> List[str]:
        return [s.strip().lower() for s in self.COLLEGE_EMAIL_SUFFIXES.split(",") if s.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()