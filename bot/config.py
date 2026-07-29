"""Configuration for the booking bot. Everything comes from environment
variables so one codebase serves any business — salon, clinic, consultant.

Zero-credential demo: without Google credentials the bot uses a mock
calendar; without a Telegram token you can still exercise the full flow
with `python -m bot.console`.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")

BUSINESS_NAME = os.getenv("BUSINESS_NAME", "Glow Studio")
TIMEZONE = os.getenv("TIMEZONE", "Europe/Paris")
TZ = ZoneInfo(TIMEZONE)

# Business hours (24h clock) and working days (0=Monday ... 6=Sunday)
OPEN_HOUR = int(os.getenv("OPEN_HOUR", "9"))
CLOSE_HOUR = int(os.getenv("CLOSE_HOUR", "18"))
WORK_DAYS = {int(d) for d in os.getenv("WORK_DAYS", "0,1,2,3,4,5").split(",")}

SLOT_STEP_MINUTES = int(os.getenv("SLOT_STEP_MINUTES", "30"))
MIN_LEAD_MINUTES = int(os.getenv("MIN_LEAD_MINUTES", "60"))  # no bookings sooner than this
MAX_SLOTS_OFFERED = int(os.getenv("MAX_SLOTS_OFFERED", "6"))
SEARCH_DAYS_DEFAULT = int(os.getenv("SEARCH_DAYS_DEFAULT", "3"))


@dataclass(frozen=True)
class Service:
    id: int
    name: str
    minutes: int


def _parse_services(raw: str) -> list[Service]:
    services = []
    for i, chunk in enumerate(raw.split(",")):
        name, _, minutes = chunk.strip().partition(":")
        services.append(Service(id=i, name=name.strip(), minutes=int(minutes or 60)))
    return services


# "Name:duration_minutes" pairs, comma separated
SERVICES = _parse_services(os.getenv("SERVICES", "Haircut:30,Coloring:90,Beard trim:20,Manicure:45"))

# Google Calendar (optional — mock calendar without it)
GOOGLE_CALENDAR_ID = os.getenv("GOOGLE_CALENDAR_ID", "")
GOOGLE_SERVICE_ACCOUNT_FILE = os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "")

# Anthropic (optional — smarter natural-language parsing)
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

DB_PATH = DATA_DIR / "bookings.db"
