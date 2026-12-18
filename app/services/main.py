"""FastAPI application factory and lifespan for Market Tracker.

Routes live in app/api/*, Telegram wiring in app/bot/application.py. This
module only assembles them.
"""

import logging
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api import ai, health, market, mcp
from app.bot.application import build_application, start_bot, stop_bot

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# httpx logs every request URL at INFO. python-telegram-bot puts the bot token
# in the URL path, so leaving this at INFO writes the token into the logs on
# every API call. Raise the threshold rather than redacting after the fact.
logging.getLogger("httpx").setLevel(logging.WARNING)

load_dotenv()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Run the Telegram bot alongside the API for the life of the process."""
    logger.info("Initializing Telegram Bot...")
    tg_app = build_application()

    if tg_app is None:
        logger.warning("Application initialized without the Telegram Bot.")
        yield
        return

    watchdog_task = await start_bot(tg_app)
    logger.info("Application initialized. Telegram Bot active. Background polling disabled.")

    yield

    logger.info("Shutting down Application...")
    await stop_bot(tg_app, watchdog_task)
    logger.info("Shutdown complete.")


def create_app() -> FastAPI:
    """Build the FastAPI application with CORS and all routers mounted."""
    application = FastAPI(
        title="Optimized Market API",
        version=__version__,
        lifespan=lifespan,
    )

    allowed_origins = os.getenv("ALLOWED_ORIGINS", "").split(",")
    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(market.router)
    application.include_router(ai.router)
    application.include_router(mcp.router)
    application.include_router(health.router)

    return application


app = create_app()
