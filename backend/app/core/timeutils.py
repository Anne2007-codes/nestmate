"""Timezone-aware date/time helpers (meal times, cutoffs, billing months)."""
from calendar import monthrange
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from app.core.config import settings

LOCAL_TZ = ZoneInfo(settings.TIMEZONE)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def now_local() -> datetime:
    return now_utc().astimezone(LOCAL_TZ)


def today_local() -> date:
    return now_local().date()


def _parse_hhmm(value: str) -> time:
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


MEAL_TIMES = {"lunch": _parse_hhmm(settings.LUNCH_TIME), "dinner": _parse_hhmm(settings.DINNER_TIME)}


def meal_datetime(service_date: date, meal_type: str) -> datetime:
    """Scheduled delivery time of a meal, timezone-aware (UTC)."""
    local = datetime.combine(service_date, MEAL_TIMES[meal_type], tzinfo=LOCAL_TZ)
    return local.astimezone(timezone.utc)


def cutoff_datetime(service_date: date, meal_type: str, cutoff_hours: int | None = None) -> datetime:
    hours = settings.TIFFIN_CUTOFF_HOURS if cutoff_hours is None else cutoff_hours
    return meal_datetime(service_date, meal_type) - timedelta(hours=hours)


def month_bounds(year: int, month: int) -> tuple[date, date]:
    return date(year, month, 1), date(year, month, monthrange(year, month)[1])


def daterange(start: date, end: date):
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)
