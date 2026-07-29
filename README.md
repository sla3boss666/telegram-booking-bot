# 🤖 Telegram Booking Bot — natural language → Google Calendar → confirmed

A booking assistant your customers talk to like a human. It understands
*"I'd like a haircut tomorrow afternoon"*, checks the **real Google Calendar**
for conflicts, offers free slots as tap-to-book buttons, and confirms — with
the event created on the business calendar instantly.

```mermaid
flowchart LR
    A["Hi! Haircut tomorrow<br/>afternoon?"] --> B[NLU<br/>intent · service · time window]
    B --> C[Google Calendar<br/>free/busy check]
    C --> D[Slot buttons<br/>Thu 14:00 · Thu 14:30 · …]
    D --> E[Tap to confirm]
    E --> F[📅 Event created<br/>+ confirmation message]
```

## Try it with zero credentials

```bash
pip install -r requirements.txt      # or: uv pip install -r requirements.txt
python -m bot.console
```

The console demo runs the **exact same** NLU + availability engine + mock
calendar as the live bot:

```
you  > I'd like a haircut tomorrow afternoon
bot  > Free Haircut slots (30 min):
       [0] Thu 30 Jul · 14:00
       [1] Thu 30 Jul · 14:30
       ...
you  > pick a number: 0
bot  > ✅ Booked Haircut, Thu 30 Jul 14:00–14:30. See you at Glow Studio!
```

Notice the 13:00–14:00 lunch break and a pre-booked 10:00–11:30 block are
never offered — the mock calendar has realistic busy periods.

## Going live (10 minutes)

1. **Telegram token** — message [@BotFather](https://t.me/botfather) → `/newbot`
   → copy the token into `.env` (`TELEGRAM_BOT_TOKEN=...`).
2. Run `python -m bot.main` — the bot is live with the mock calendar already.
3. **Google Calendar (optional)** — Google Cloud Console → enable *Google
   Calendar API* → create a **service account** → download the JSON key →
   share the business calendar with the service-account email ("Make changes
   to events") → set `GOOGLE_CALENDAR_ID` and `GOOGLE_SERVICE_ACCOUNT_FILE`.
4. **Smarter language understanding (optional)** — set `ANTHROPIC_API_KEY`
   and the bot parses requests with Claude (structured outputs), gracefully
   falling back to the built-in rule engine on any error.

## What it handles

| Customer says | Bot does |
|---|---|
| "haircut tomorrow afternoon" | offers slots 12:00–17:00 tomorrow |
| "any coloring slots friday morning?" | 90-min slots, Friday 7:00–12:00 |
| "can I come tomorrow at 3pm?" | slots from 15:00 (2-hour window) |
| "I want an appointment" | asks which service (buttons), then offers slots |
| "cancel my appointment" / `/mybookings` | lists bookings with cancel buttons |
| Slot got taken meanwhile | detects the conflict, offers fresh times |

Everything is configured per business in `.env` — services & durations,
opening hours, working days, lead time, timezone. No code changes needed.

## Architecture

| Module | Responsibility |
|---|---|
| `bot/nlu.py` | intent + service + time-window extraction (rules / Claude) |
| `bot/slots.py` | availability engine: business hours − busy blocks − lead time |
| `bot/calendar_client.py` | `GoogleCalendar` (freebusy + events API) / `MockCalendar` |
| `bot/storage.py` | SQLite booking records per chat (list & cancel) |
| `bot/main.py` | Telegram handlers, inline keyboards, double-booking guard |
| `bot/console.py` | zero-credential interactive demo |

## Tests

```bash
pytest
```

15 tests cover intent detection, fuzzy service matching, time-window
extraction ("tomorrow afternoon", "friday morning", explicit times), business
hours, lead time, busy-block exclusion, closed days, and services that don't
fit before closing time.

## Adapting this to your business

- **WhatsApp instead?** The NLU, slots and calendar modules are
  transport-agnostic — swap `main.py` for a WhatsApp Business Cloud API
  webhook (or Twilio) and everything else stays.
- **Reminders** — a small APScheduler job can DM customers 24h before.
- **Deposits** — add a Stripe payment link step before confirming the event.
- **Multiple staff calendars** — query freebusy across several calendars and
  tag slots per stylist.

*Built with python-telegram-bot 21, Google Calendar API, dateparser, Claude API (optional).*
