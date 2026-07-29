"""Availability engine: turn business hours + calendar busy blocks into
bookable slots."""
from __future__ import annotations

from datetime import datetime, time, timedelta

from . import config


def _overlaps(start: datetime, end: datetime, busy: list[tuple[datetime, datetime]]) -> bool:
    return any(start < b_end and end > b_start for b_start, b_end in busy)


def generate_slots(
    window_start: datetime,
    window_end: datetime,
    busy: list[tuple[datetime, datetime]],
    duration_minutes: int,
    now: datetime | None = None,
    limit: int | None = None,
) -> list[datetime]:
    """All bookable start times inside the window, honoring business hours,
    the minimum lead time, and existing calendar events."""
    now = now or datetime.now(config.TZ)
    limit = limit or config.MAX_SLOTS_OFFERED
    earliest = now + timedelta(minutes=config.MIN_LEAD_MINUTES)
    duration = timedelta(minutes=duration_minutes)
    step = timedelta(minutes=config.SLOT_STEP_MINUTES)

    slots: list[datetime] = []
    day = window_start.date()
    while day <= window_end.date() and len(slots) < limit:
        if day.weekday() in config.WORK_DAYS:
            cursor = datetime.combine(day, time(config.OPEN_HOUR), tzinfo=window_start.tzinfo)
            close = datetime.combine(day, time(config.CLOSE_HOUR), tzinfo=window_start.tzinfo)
            while cursor + duration <= close and len(slots) < limit:
                if (
                    cursor >= earliest
                    and cursor >= window_start
                    and cursor + duration <= window_end + timedelta(minutes=1)
                    and not _overlaps(cursor, cursor + duration, busy)
                ):
                    slots.append(cursor)
                cursor += step
        day += timedelta(days=1)
    return slots
