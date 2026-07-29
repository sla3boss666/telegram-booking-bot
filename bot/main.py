"""Telegram booking bot.

Flow: free-text message -> NLU -> calendar availability -> slot buttons
      -> tap to confirm -> event created + confirmation.

Run:  python -m bot.main   (requires TELEGRAM_BOT_TOKEN)
Demo without any token:  python -m bot.console
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from . import config, nlu, slots, storage
from .calendar_client import get_calendar
from .config import Service

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger(__name__)

WELCOME = (
    f"👋 Welcome to *{config.BUSINESS_NAME}*!\n\n"
    "Just tell me what you need in plain language, e.g.\n"
    "· _\"I'd like a haircut tomorrow afternoon\"_\n"
    "· _\"Any coloring slots on Friday?\"_\n\n"
    "Commands:\n"
    "/mybookings — view or cancel your appointments\n"
    "/help — how this works"
)

SERVICES_LINE = "\n".join(f"· {s.name} ({s.minutes} min)" for s in config.SERVICES)


def fmt_slot(dt: datetime) -> str:
    return dt.strftime("%a %d %b · %H:%M")


def slot_keyboard(service: Service, options: list[datetime]) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(fmt_slot(s), callback_data=f"s|{service.id}|{s.strftime('%Y%m%d%H%M')}")
        for s in options
    ]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    return InlineKeyboardMarkup(rows)


async def offer_slots(message, context: ContextTypes.DEFAULT_TYPE,
                      service: Service, window_start: datetime, window_end: datetime) -> None:
    calendar = get_calendar()
    busy = calendar.get_busy(window_start, window_end)
    options = slots.generate_slots(window_start, window_end, busy, service.minutes)

    if not options:
        wider = slots.generate_slots(
            window_start, window_start + timedelta(days=7),
            calendar.get_busy(window_start, window_start + timedelta(days=7)),
            service.minutes,
        )
        if not wider:
            await message.reply_text("Sorry, I couldn't find any availability. Please try another day.")
            return
        await message.reply_text(
            f"No {service.name} slots in that window 😕 — here are the next available times:",
            reply_markup=slot_keyboard(service, wider),
        )
        return

    await message.reply_text(
        f"Here's what's free for a *{service.name}* ({service.minutes} min):",
        parse_mode="Markdown",
        reply_markup=slot_keyboard(service, options),
    )


# ------------------------------------------------------------- handlers

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(WELCOME, parse_mode="Markdown")


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        f"I book appointments at {config.BUSINESS_NAME}.\n\nServices:\n{SERVICES_LINE}\n\n"
        "Tell me the service and when suits you — I'll check the calendar and "
        "offer real free slots. Tap one to confirm."
    )


async def cmd_mybookings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    bookings = storage.active_bookings(update.effective_chat.id)
    if not bookings:
        await update.message.reply_text("You have no upcoming bookings.")
        return
    for b in bookings:
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("❌ Cancel this booking", callback_data=f"x|{b.id}")
        ]])
        await update.message.reply_text(
            f"📅 {b.service} — {fmt_slot(b.start)}", reply_markup=keyboard
        )


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = update.message.text
    parsed = nlu.parse(text)
    log.info("NLU (%s): intent=%s service=%s window=%s..%s",
             parsed.engine, parsed.intent,
             parsed.service.name if parsed.service else None,
             parsed.window_start, parsed.window_end)

    if parsed.intent == "greet":
        await update.message.reply_text(WELCOME, parse_mode="Markdown")
        return
    if parsed.intent == "help":
        await cmd_help(update, context)
        return
    if parsed.intent in ("cancel", "list"):
        await cmd_mybookings(update, context)
        return
    if parsed.intent != "book":
        await update.message.reply_text(
            "I can book appointments for you 🙂 Try something like "
            "\"haircut tomorrow afternoon\".\n\nServices:\n" + SERVICES_LINE
        )
        return

    window_start = parsed.window_start or datetime.now(config.TZ)
    window_end = parsed.window_end or window_start + timedelta(days=config.SEARCH_DAYS_DEFAULT)

    if parsed.service is None:
        # Remember the requested window; ask which service
        context.user_data["pending_window"] = (window_start.isoformat(), window_end.isoformat())
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton(f"{s.name} ({s.minutes} min)", callback_data=f"svc|{s.id}")]
            for s in config.SERVICES
        ])
        await update.message.reply_text("Sure! Which service would you like?", reply_markup=keyboard)
        return

    await offer_slots(update.message, context, parsed.service, window_start, window_end)


async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    kind, _, payload = query.data.partition("|")

    if kind == "svc":
        service = config.SERVICES[int(payload)]
        start_iso, end_iso = context.user_data.pop(
            "pending_window",
            (datetime.now(config.TZ).isoformat(),
             (datetime.now(config.TZ) + timedelta(days=config.SEARCH_DAYS_DEFAULT)).isoformat()),
        )
        await query.edit_message_text(f"Looking for {service.name} slots…")
        await offer_slots(query.message, context,
                          service, datetime.fromisoformat(start_iso), datetime.fromisoformat(end_iso))
        return

    if kind == "s":
        service_id, _, stamp = payload.partition("|")
        service = config.SERVICES[int(service_id)]
        start = datetime.strptime(stamp, "%Y%m%d%H%M").replace(tzinfo=config.TZ)
        end = start + timedelta(minutes=service.minutes)
        user = query.from_user
        customer = user.full_name or user.username or "Customer"

        calendar = get_calendar()
        # Re-check the slot is still free (someone may have booked meanwhile)
        if any(start < b_end and end > b_start for b_start, b_end in calendar.get_busy(start, end)):
            await query.edit_message_text("Oops — that slot was just taken. Ask me again for fresh times!")
            return

        event_id = calendar.create_event(
            start, end,
            summary=f"{service.name} — {customer}",
            description=f"Booked via Telegram by {customer} (chat {query.message.chat_id})",
        )
        storage.add_booking(query.message.chat_id, customer, service.name, start, end, event_id)
        await query.edit_message_text(
            f"✅ Booked!\n\n📅 *{service.name}*\n🕐 {fmt_slot(start)}–{end.strftime('%H:%M')}\n"
            f"📍 {config.BUSINESS_NAME}\n\n"
            "See you then! Use /mybookings to view or cancel.",
            parse_mode="Markdown",
        )
        return

    if kind == "x":
        booking = storage.cancel_booking(int(payload), query.message.chat_id)
        if booking is None:
            await query.edit_message_text("That booking was already cancelled.")
            return
        try:
            get_calendar().delete_event(booking.event_id)
        except Exception as exc:
            log.warning("Could not delete calendar event %s: %s", booking.event_id, exc)
        await query.edit_message_text(
            f"❌ Cancelled: {booking.service} on {fmt_slot(booking.start)}.\n"
            "Message me any time to rebook!"
        )


def main() -> None:
    if not config.TELEGRAM_BOT_TOKEN:
        raise SystemExit(
            "TELEGRAM_BOT_TOKEN is not set.\n"
            "Get one from @BotFather on Telegram, put it in .env, and rerun.\n"
            "No token yet? Try the console demo: python -m bot.console"
        )
    app = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("mybookings", cmd_mybookings))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    log.info("Bot started (calendar backend: %s)", get_calendar().name)
    app.run_polling()


if __name__ == "__main__":
    main()
