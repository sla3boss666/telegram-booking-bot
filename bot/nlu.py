"""Natural-language understanding for booking requests.

Two engines behind one function:

* Rule-based (always available, zero cost): keyword intents, fuzzy service
  matching, and `dateparser` for "tomorrow afternoon" / "next Tuesday at 3pm".
* Claude (optional, when ANTHROPIC_API_KEY is set): structured-output
  extraction that handles messier phrasing in any language. Falls back to
  the rule engine on any API error.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from typing import Optional

import dateparser.search

from . import config
from .config import Service

log = logging.getLogger(__name__)

INTENTS = ("book", "cancel", "list", "greet", "help", "other")


@dataclass
class ParsedRequest:
    intent: str = "other"
    service: Optional[Service] = None
    window_start: Optional[datetime] = None
    window_end: Optional[datetime] = None
    engine: str = "rules"
    notes: list = field(default_factory=list)


# ------------------------------------------------------------- rules

BOOK_WORDS = ["book", "appointment", "reserve", "schedule", "slot", "available",
              "availability", "free", "come in", "rendez-vous", "rdv", "when can"]
CANCEL_WORDS = ["cancel", "annuler", "call off", "delete my"]
LIST_WORDS = ["my booking", "my appointment", "mes rendez", "upcoming"]
GREET_WORDS = ["hello", "hi", "hey", "bonjour", "salut", "good morning", "good afternoon"]
HELP_WORDS = ["help", "aide", "what can you"]

TIME_PATTERN = re.compile(
    r"\b\d{1,2}:\d{2}\b|\b\d{1,2}\s*(am|pm)\b|\b\d{1,2}h(\d{2})?\b|\bat\s+\d{1,2}\b|\bnoon\b|\bmidday\b",
    re.IGNORECASE,
)


def detect_intent(text: str) -> str:
    t = text.lower()
    if any(w in t for w in CANCEL_WORDS):
        return "cancel"
    if any(w in t for w in LIST_WORDS):
        return "list"
    if any(w in t for w in BOOK_WORDS) or match_service(text):
        return "book"
    if any(w in t for w in HELP_WORDS):
        return "help"
    if any(t.startswith(w) or f" {w}" in f" {t}" for w in GREET_WORDS):
        return "greet"
    return "other"


def match_service(text: str) -> Optional[Service]:
    t = text.lower()
    for service in config.SERVICES:
        if service.name.lower() in t:
            return service
    # fuzzy: a word of 4+ letters that prefixes a service name ("hair" -> Haircut)
    for token in re.findall(r"[a-zà-ÿ]{4,}", t):
        for service in config.SERVICES:
            if service.name.lower().startswith(token[:4]):
                return service
    return None


def extract_window(text: str, now: datetime) -> tuple[Optional[datetime], Optional[datetime]]:
    """Turn 'tomorrow afternoon' / 'friday at 10' into a concrete search window."""
    t = text.lower()
    found = dateparser.search.search_dates(
        t,
        languages=["en", "fr"],
        settings={
            "PREFER_DATES_FROM": "future",
            "RELATIVE_BASE": now.replace(tzinfo=None),
        },
    )
    if not found:
        return None, None

    parsed = found[-1][1]
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=now.tzinfo)

    if TIME_PATTERN.search(t):
        # Explicit time: look for slots from that time onwards (2h window)
        return parsed, parsed + timedelta(hours=2)

    # Whole-day request, refined by part-of-day words
    day = parsed.date()
    ranges = {
        "morning": (7, 12), "matin": (7, 12),
        "afternoon": (12, 17), "après-midi": (12, 17), "apres-midi": (12, 17),
        "evening": (17, 22), "soir": (17, 22),
    }
    for word, (h1, h2) in ranges.items():
        if word in t:
            return (datetime.combine(day, time(h1), tzinfo=now.tzinfo),
                    datetime.combine(day, time(h2), tzinfo=now.tzinfo))
    return (datetime.combine(day, time(0, 0), tzinfo=now.tzinfo),
            datetime.combine(day, time(23, 59), tzinfo=now.tzinfo))


def parse_rules(text: str, now: datetime) -> ParsedRequest:
    intent = detect_intent(text)
    service = match_service(text)
    start, end = extract_window(text, now)
    if intent == "book" and start is None:
        start, end = now, now + timedelta(days=config.SEARCH_DAYS_DEFAULT)
    return ParsedRequest(intent=intent, service=service,
                         window_start=start, window_end=end, engine="rules")


# ------------------------------------------------------------- Claude

CLAUDE_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": list(INTENTS)},
        "service": {"type": ["string", "null"],
                    "description": "Exact service name from the list, or null"},
        "window_start": {"type": ["string", "null"],
                         "description": "ISO 8601 start of the requested time window"},
        "window_end": {"type": ["string", "null"],
                       "description": "ISO 8601 end of the requested time window"},
    },
    "required": ["intent", "service", "window_start", "window_end"],
    "additionalProperties": False,
}


def parse_claude(text: str, now: datetime) -> ParsedRequest:
    """LLM-powered parsing with structured output; raises on API problems."""
    import anthropic

    client = anthropic.Anthropic()
    services = ", ".join(s.name for s in config.SERVICES)
    response = client.messages.create(
        model="claude-opus-5",
        max_tokens=1024,
        output_config={
            "format": {"type": "json_schema", "schema": CLAUDE_SCHEMA},
            "effort": "low",
        },
        system=(
            "You extract booking intents for an appointment bot.\n"
            f"Current local time: {now.isoformat()} ({config.TIMEZONE}).\n"
            f"Available services: {services}.\n"
            "Map the user's message to intent, service (exact name from the list "
            "or null), and the requested time window as ISO 8601 datetimes. "
            "For a vague day ('tomorrow') use the whole day; 'afternoon' means "
            "12:00-17:00; an explicit time means a 2-hour window from that time. "
            "If no date is mentioned for a booking, use now until 3 days from now."
        ),
        messages=[{"role": "user", "content": text}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("Claude declined the request")

    data = json.loads(next(b.text for b in response.content if b.type == "text"))
    service = next((s for s in config.SERVICES if s.name == data["service"]), None)

    def to_dt(value: Optional[str]) -> Optional[datetime]:
        if not value:
            return None
        parsed = datetime.fromisoformat(value)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=now.tzinfo)

    return ParsedRequest(
        intent=data["intent"], service=service,
        window_start=to_dt(data["window_start"]), window_end=to_dt(data["window_end"]),
        engine="claude",
    )


def parse(text: str, now: Optional[datetime] = None) -> ParsedRequest:
    now = now or datetime.now(config.TZ)
    if config.ANTHROPIC_API_KEY:
        try:
            return parse_claude(text, now)
        except Exception as exc:  # any API/parse problem -> free local fallback
            log.warning("Claude NLU failed (%s); using rule-based parser", exc)
    return parse_rules(text, now)
