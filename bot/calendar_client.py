"""Calendar backends.

* ``GoogleCalendar`` — real availability via the freebusy API and event
  creation on the business calendar (service-account auth).
* ``MockCalendar`` — deterministic demo calendar with realistic busy blocks
  (daily lunch break + a few pre-booked appointments), so the bot shows
  believable partial availability with zero credentials.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, time, timedelta

from . import config

log = logging.getLogger(__name__)


class MockCalendar:
    name = "mock"

    def __init__(self) -> None:
        self._events: dict[str, tuple[datetime, datetime, str]] = {}

    def _seed_busy(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
        """Lunch break every workday + a 10:00-11:30 block tomorrow."""
        busy = []
        day = start.date()
        while day <= end.date():
            if day.weekday() in config.WORK_DAYS:
                busy.append((
                    datetime.combine(day, time(13, 0), tzinfo=config.TZ),
                    datetime.combine(day, time(14, 0), tzinfo=config.TZ),
                ))
            day += timedelta(days=1)
        tomorrow = (datetime.now(config.TZ) + timedelta(days=1)).date()
        busy.append((
            datetime.combine(tomorrow, time(10, 0), tzinfo=config.TZ),
            datetime.combine(tomorrow, time(11, 30), tzinfo=config.TZ),
        ))
        return busy

    def get_busy(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
        busy = self._seed_busy(start, end)
        busy.extend((s, e) for s, e, _ in self._events.values())
        return busy

    def create_event(self, start: datetime, end: datetime, summary: str, description: str = "") -> str:
        event_id = f"mock-{uuid.uuid4().hex[:10]}"
        self._events[event_id] = (start, end, summary)
        log.info("MockCalendar: created %s (%s)", summary, start.isoformat())
        return event_id

    def delete_event(self, event_id: str) -> None:
        self._events.pop(event_id, None)
        log.info("MockCalendar: deleted %s", event_id)


class GoogleCalendar:
    name = "google"
    SCOPES = ["https://www.googleapis.com/auth/calendar"]

    def __init__(self) -> None:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build

        credentials = service_account.Credentials.from_service_account_file(
            config.GOOGLE_SERVICE_ACCOUNT_FILE, scopes=self.SCOPES
        )
        self.service = build("calendar", "v3", credentials=credentials, cache_discovery=False)
        self.calendar_id = config.GOOGLE_CALENDAR_ID

    def get_busy(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
        body = {
            "timeMin": start.isoformat(),
            "timeMax": end.isoformat(),
            "timeZone": config.TIMEZONE,
            "items": [{"id": self.calendar_id}],
        }
        result = self.service.freebusy().query(body=body).execute()
        periods = result["calendars"][self.calendar_id].get("busy", [])
        return [
            (datetime.fromisoformat(p["start"]), datetime.fromisoformat(p["end"]))
            for p in periods
        ]

    def create_event(self, start: datetime, end: datetime, summary: str, description: str = "") -> str:
        event = {
            "summary": summary,
            "description": description,
            "start": {"dateTime": start.isoformat(), "timeZone": config.TIMEZONE},
            "end": {"dateTime": end.isoformat(), "timeZone": config.TIMEZONE},
        }
        created = self.service.events().insert(calendarId=self.calendar_id, body=event).execute()
        return created["id"]

    def delete_event(self, event_id: str) -> None:
        self.service.events().delete(calendarId=self.calendar_id, eventId=event_id).execute()


_calendar = None


def get_calendar():
    """Singleton: Google when configured, otherwise the mock."""
    global _calendar
    if _calendar is None:
        if config.GOOGLE_CALENDAR_ID and config.GOOGLE_SERVICE_ACCOUNT_FILE:
            _calendar = GoogleCalendar()
        else:
            log.info("No Google credentials configured — using MockCalendar (demo mode)")
            _calendar = MockCalendar()
    return _calendar
