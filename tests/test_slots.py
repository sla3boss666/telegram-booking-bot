from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from bot import config
from bot.slots import generate_slots

TZ = ZoneInfo("Europe/Paris")
# Wednesday 08:00 — before opening
NOW = datetime(2026, 7, 29, 8, 0, tzinfo=TZ)
DAY_START = datetime(2026, 7, 29, 0, 0, tzinfo=TZ)
DAY_END = datetime(2026, 7, 29, 23, 59, tzinfo=TZ)


def test_slots_respect_business_hours():
    slots = generate_slots(DAY_START, DAY_END, busy=[], duration_minutes=30, now=NOW, limit=100)
    assert slots, "expected some slots"
    assert all(s.hour >= config.OPEN_HOUR for s in slots)
    assert all((s + timedelta(minutes=30)).hour <= config.CLOSE_HOUR for s in slots)


def test_slots_respect_lead_time():
    slots = generate_slots(DAY_START, DAY_END, busy=[], duration_minutes=30, now=NOW, limit=100)
    earliest_allowed = NOW + timedelta(minutes=config.MIN_LEAD_MINUTES)
    assert all(s >= earliest_allowed for s in slots)


def test_busy_blocks_are_excluded():
    busy = [(datetime(2026, 7, 29, 10, 0, tzinfo=TZ), datetime(2026, 7, 29, 12, 0, tzinfo=TZ))]
    slots = generate_slots(DAY_START, DAY_END, busy=busy, duration_minutes=60, now=NOW, limit=100)
    for s in slots:
        s_end = s + timedelta(minutes=60)
        assert not (s < busy[0][1] and s_end > busy[0][0]), f"slot {s} overlaps busy block"


def test_sunday_is_closed():
    sunday = datetime(2026, 8, 2, 0, 0, tzinfo=TZ)  # a Sunday, not in default WORK_DAYS
    slots = generate_slots(sunday, sunday + timedelta(hours=23), busy=[],
                           duration_minutes=30, now=NOW, limit=100)
    assert slots == []


def test_long_service_needs_room_before_close():
    late_window = (datetime(2026, 7, 29, 17, 0, tzinfo=TZ), DAY_END)
    slots = generate_slots(*late_window, busy=[], duration_minutes=90, now=NOW, limit=100)
    assert slots == []  # 90 min starting 17:00+ won't fit before 18:00 close


def test_limit_is_honored():
    slots = generate_slots(DAY_START, DAY_END + timedelta(days=5), busy=[],
                           duration_minutes=30, now=NOW, limit=4)
    assert len(slots) == 4
