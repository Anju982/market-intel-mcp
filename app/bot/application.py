"""Telegram application construction, command registration and lifecycle."""

import asyncio
import logging
import os
from typing import Optional

from telegram.ext import Application, ApplicationBuilder, CommandHandler, ContextTypes

from app.api.deps import FINHUB_API_KEY, news_store, price_store
from app.bot.telegram_bot import (
    aliases_command,
    analyze_command,
    calendar_command,
    chart_command,
    chat_command,
    dividends_command,
    flash_alert_watchdog,
    hello_command,
    help_command,
    intel_command,
    monitor_command,
    mood_command,
    movers_command,
    news_command,
    price_command,
    provider_command,
    resolve_command,
    sentiment_command,
    start_command,
    vision_command,
    world_command,
)
from app.core.websocket_manager import WebSocketManager

logger = logging.getLogger(__name__)

# Command name -> handler. Keeping this as data rather than 20 add_handler
# calls means /help and the registration loop cannot drift apart.
COMMAND_HANDLERS = {
    "hello": hello_command,
    "start": start_command,
    "help": help_command,
    "price": price_command,
    "news": news_command,
    "intel": intel_command,
    "analyze": analyze_command,
    "vision": vision_command,
    "chart": chart_command,
    "chat": chat_command,
    "resolve": resolve_command,
    "calendar": calendar_command,
    "dividends": dividends_command,
    "sentiment": sentiment_command,
    "movers": movers_command,
    "aliases": aliases_command,
    "mood": mood_command,
    "monitor": monitor_command,
    "world": world_command,
    "provider": provider_command,
}

WATCHDOG_STARTUP_DELAY_SECONDS = 20
WATCHDOG_INTERVAL_SECONDS = 600


async def _error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Log any exception raised while handling an update."""
    logger.error(f"Exception while handling an update: {context.error}")


def build_application() -> Optional[Application]:
    """Build the Telegram application, or None when no token is configured."""
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        logger.error("TELEGRAM_BOT_TOKEN not found! Bot will not start.")
        return None

    tg_app = ApplicationBuilder().token(token).build()

    for command, handler in COMMAND_HANDLERS.items():
        tg_app.add_handler(CommandHandler(command, handler))
    tg_app.add_error_handler(_error_handler)

    # Handlers reach the live stores through bot_data.
    tg_app.bot_data["price_store"] = price_store
    tg_app.bot_data["news_store"] = news_store
    tg_app.bot_data["ws_manager"] = WebSocketManager(FINHUB_API_KEY)

    return tg_app


async def _watchdog_loop(tg_app: Application) -> None:
    """Poll the OSINT flash-alert watchdog on a fixed interval."""
    await asyncio.sleep(WATCHDOG_STARTUP_DELAY_SECONDS)

    # flash_alert_watchdog only reads .application and .bot off its context,
    # so a minimal stand-in avoids pulling in the JobQueue extra.
    class _WatchdogContext:
        def __init__(self, application: Application):
            self.application = application
            self.bot = application.bot

    ctx = _WatchdogContext(tg_app)
    while True:
        try:
            await flash_alert_watchdog(ctx)
        except Exception as e:
            logger.error(f"Watchdog loop error: {e}")
        await asyncio.sleep(WATCHDOG_INTERVAL_SECONDS)


async def start_bot(tg_app: Application) -> Optional[asyncio.Task]:
    """Start polling and the watchdog. Returns the watchdog task, if started."""
    try:
        await tg_app.initialize()
        await tg_app.start()
        await tg_app.updater.start_polling()
        logger.info("Telegram Bot started in polling mode.")
    except Exception as e:
        logger.error(f"Failed to start Telegram Bot: {e}")
        return None

    watchdog_task = asyncio.create_task(_watchdog_loop(tg_app))
    logger.info("OSINT Flash Watchdog started.")
    return watchdog_task


async def stop_bot(tg_app: Application, watchdog_task: Optional[asyncio.Task] = None) -> None:
    """Cancel the watchdog and shut the Telegram application down cleanly."""
    if watchdog_task is not None:
        watchdog_task.cancel()
        try:
            await watchdog_task
        except asyncio.CancelledError:
            pass

    try:
        if tg_app.updater.running:
            await tg_app.updater.stop()
        await tg_app.stop()
        await tg_app.shutdown()
        logger.info("Telegram Bot stopped.")
    except Exception as e:
        logger.error(f"Error during bot shutdown: {e}")
