"""Time in one place, so that tests can move it. Business dates are always IST."""

from datetime import UTC, date, datetime, time, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

# Our assumption (the TMS does not define slot hours): the hour at which a slot is over.
SLOT_ENDS = {"morning": 12, "afternoon": 16, "evening": 20}
SLOTS = tuple(SLOT_ENDS)
MAX_DAYS_AHEAD = 3
SUNDAY = 6


class Clock:
    def now(self) -> datetime:
        return datetime.now(UTC)

    def ist(self) -> datetime:
        return self.now().astimezone(IST)


class FixedClock(Clock):
    def __init__(self, at: datetime):
        self.at = at

    def now(self) -> datetime:
        return self.at.astimezone(UTC)

    def advance(self, **kwargs) -> None:
        self.at += timedelta(**kwargs)


def date_problem(day: date, slot: str | None, now_ist: datetime) -> str | None:
    """Why this date cannot be booked: 'past', 'too_far', 'sunday', 'slot_over' or None."""
    today = now_ist.date()
    if day < today:
        return "past"
    if day.weekday() == SUNDAY:  # the more useful reason when a Sunday is also too far away
        return "sunday"
    if day > today + timedelta(days=MAX_DAYS_AHEAD):
        return "too_far"
    if day == today and now_ist.hour >= (SLOT_ENDS[slot] if slot else max(SLOT_ENDS.values())):
        return "slot_over"
    return None


def slot_end(booked: dict) -> datetime:
    return datetime.combine(date.fromisoformat(booked["date"]), time(SLOT_ENDS[booked["slot"]]), IST)


def nearest_bookable(day: date, slot: str | None, now_ist: datetime) -> date:
    """The closest bookable day to the one asked for, later days first."""
    today = now_ist.date()
    window = [today + timedelta(days=i) for i in range(MAX_DAYS_AHEAD + 1)]
    options = [d for d in window if date_problem(d, slot, now_ist) is None]
    return min(options, key=lambda d: (abs((d - day).days), d < day))
