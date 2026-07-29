from datetime import datetime
from zoneinfo import ZoneInfo

from bot import config
from bot.nlu import detect_intent, extract_window, match_service, parse_rules

TZ = ZoneInfo("Europe/Paris")
NOW = datetime(2026, 7, 29, 9, 0, tzinfo=TZ)  # a Wednesday


def test_intent_booking():
    assert detect_intent("I'd like to book a haircut") == "book"
    assert detect_intent("any slots on friday?") == "book"
    assert detect_intent("do you have availability tomorrow") == "book"


def test_intent_service_only_counts_as_booking():
    assert detect_intent("haircut tomorrow?") == "book"


def test_intent_cancel_and_list():
    assert detect_intent("I need to cancel my appointment") == "cancel"
    assert detect_intent("show my bookings please") == "list"


def test_intent_greeting():
    assert detect_intent("hello there") == "greet"


def test_service_exact_and_fuzzy():
    assert match_service("book a haircut please").name == "Haircut"
    assert match_service("need my hair done").name == "Haircut"
    assert match_service("manicure friday").name == "Manicure"
    assert match_service("just saying hi") is None


def test_window_tomorrow_afternoon():
    start, end = extract_window("haircut tomorrow afternoon", NOW)
    assert start.date() == datetime(2026, 7, 30).date()
    assert start.hour == 12 and end.hour == 17


def test_window_explicit_time_is_narrow():
    start, end = extract_window("can I come tomorrow at 3pm?", NOW)
    assert start.hour == 15
    assert (end - start).total_seconds() == 2 * 3600


def test_window_defaults_when_no_date():
    parsed = parse_rules("I'd like to book a haircut", NOW)
    assert parsed.intent == "book"
    assert parsed.window_start == NOW
    assert (parsed.window_end - NOW).days == config.SEARCH_DAYS_DEFAULT


def test_full_parse():
    parsed = parse_rules("Any coloring slots friday morning?", NOW)
    assert parsed.intent == "book"
    assert parsed.service.name == "Coloring"
    assert parsed.window_start.weekday() == 4  # Friday
    assert parsed.window_start.hour == 7 and parsed.window_end.hour == 12
