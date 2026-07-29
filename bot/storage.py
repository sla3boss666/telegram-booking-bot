"""SQLite store for confirmed bookings (per Telegram chat)."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from . import config


@dataclass
class Booking:
    id: int
    chat_id: int
    user_name: str
    service: str
    start: datetime
    end: datetime
    event_id: str


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY,
            chat_id INTEGER NOT NULL,
            user_name TEXT,
            service TEXT NOT NULL,
            start_iso TEXT NOT NULL,
            end_iso TEXT NOT NULL,
            event_id TEXT,
            status TEXT DEFAULT 'confirmed',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    return conn


def add_booking(chat_id: int, user_name: str, service: str,
                start: datetime, end: datetime, event_id: str) -> int:
    with _connect() as conn:
        cursor = conn.execute(
            "INSERT INTO bookings (chat_id, user_name, service, start_iso, end_iso, event_id) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (chat_id, user_name, service, start.isoformat(), end.isoformat(), event_id),
        )
        return cursor.lastrowid


def active_bookings(chat_id: int) -> list[Booking]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, chat_id, user_name, service, start_iso, end_iso, event_id "
            "FROM bookings WHERE chat_id = ? AND status = 'confirmed' "
            "AND start_iso >= ? ORDER BY start_iso",
            (chat_id, datetime.now(config.TZ).isoformat()),
        ).fetchall()
    return [
        Booking(r[0], r[1], r[2], r[3],
                datetime.fromisoformat(r[4]), datetime.fromisoformat(r[5]), r[6])
        for r in rows
    ]


def cancel_booking(booking_id: int, chat_id: int) -> Booking | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT id, chat_id, user_name, service, start_iso, end_iso, event_id "
            "FROM bookings WHERE id = ? AND chat_id = ? AND status = 'confirmed'",
            (booking_id, chat_id),
        ).fetchone()
        if row is None:
            return None
        conn.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
    return Booking(row[0], row[1], row[2], row[3],
                   datetime.fromisoformat(row[4]), datetime.fromisoformat(row[5]), row[6])
