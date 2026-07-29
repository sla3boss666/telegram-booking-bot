"""Console demo — the full booking flow with ZERO credentials.

    python -m bot.console

Uses the same NLU, availability engine and mock calendar as the Telegram
bot, so reviewers can try the conversation logic before wiring up tokens.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from . import config, nlu, slots
from .calendar_client import get_calendar


def main() -> None:
    calendar = get_calendar()
    print(f"— {config.BUSINESS_NAME} booking bot (console demo, {calendar.name} calendar) —")
    print('Try: "I\'d like a haircut tomorrow afternoon"  ·  Ctrl+C to quit\n')

    while True:
        try:
            text = input("you  > ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nbye!")
            return
        if not text:
            continue

        parsed = nlu.parse(text)
        if parsed.intent != "book":
            print("bot  > I book appointments! Try e.g. \"haircut tomorrow afternoon\".")
            print("       Services: " + ", ".join(s.name for s in config.SERVICES))
            continue

        service = parsed.service
        if service is None:
            print("bot  > Which service? " +
                  " ".join(f"[{s.id}] {s.name}" for s in config.SERVICES))
            choice = input("you  > pick a number: ").strip()
            if not choice.isdigit() or int(choice) >= len(config.SERVICES):
                continue
            service = config.SERVICES[int(choice)]

        window_start = parsed.window_start or datetime.now(config.TZ)
        window_end = parsed.window_end or window_start + timedelta(days=config.SEARCH_DAYS_DEFAULT)
        busy = calendar.get_busy(window_start, window_end)
        options = slots.generate_slots(window_start, window_end, busy, service.minutes)

        if not options:
            print("bot  > No availability in that window — try another day.")
            continue

        print(f"bot  > Free {service.name} slots ({service.minutes} min):")
        for i, s in enumerate(options):
            print(f"       [{i}] {s.strftime('%a %d %b · %H:%M')}")
        choice = input("you  > pick a number (or Enter to skip): ").strip()
        if not choice.isdigit() or int(choice) >= len(options):
            continue
        start = options[int(choice)]
        end = start + timedelta(minutes=service.minutes)
        calendar.create_event(start, end, f"{service.name} — Console Demo User")
        print(f"bot  > ✅ Booked {service.name}, {start.strftime('%a %d %b %H:%M')}–{end.strftime('%H:%M')}."
              f" See you at {config.BUSINESS_NAME}!\n")


if __name__ == "__main__":
    main()
