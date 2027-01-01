"""Alias symbols, live quotes outside MCP, OSINT outages and the indicators command."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.api import market
from app.bot import telegram_bot
from app.core.intelligence import MarketIntelligence, SynthesisFailure
from app.core.osint.monitor_manager import MonitorManager
from app.core.ticker_resolver import ALIAS_RULES, TickerResolver
from app.internal.news_store import NewsStore


@pytest.mark.parametrize(
    ("alias", "expected_yf"),
    [
        ("russell", "^RUT"),
        ("hang seng", "^HSI"),
        ("nikkei", "^N225"),
        ("wheat", "ZW=F"),
        ("copper", "HG=F"),
        ("cocoa", "CC=F"),
        ("coffee", "KC=F"),
    ],
)
@pytest.mark.asyncio
async def test_aliases_resolve_to_real_yahoo_symbols(alias, expected_yf):
    assert alias in ALIAS_RULES
    resolver = TickerResolver(ai_client=MagicMock())
    resolver.cache = MagicMock()
    assert (await resolver.resolve(alias))["yf"] == expected_yf


@pytest.mark.parametrize("failed", [True, False])
@pytest.mark.asyncio
async def test_api_intelligence_uses_live_quote_and_does_not_cache_errors(failed):
    engine = MagicMock()
    report = SynthesisFailure("boom") if failed else "fine"
    engine.synthesize_market_view = AsyncMock(return_value=report)
    market.intelligence_cache.clear()
    with (
        patch("app.api.market.get_intelligence_engine", return_value=engine),
        patch("app.api.market.get_historical_prices", return_value=[]),
        patch("app.core.quotes.yf_core.get_ticker_info", return_value={"last_price": 5.0}) as info,
    ):
        await market.get_intelligence("GOLD")
    info.assert_called_once_with("GC=F")
    assert engine.synthesize_market_view.await_args.args[2]["price"] == 5.0
    assert bool(market.intelligence_cache) is not failed
    market.intelligence_cache.clear()


def _manager(gdelt: str, acled: str, twitter_cookies: str | None) -> MonitorManager:
    """A manager whose sources report the given outcomes without any network."""
    manager = MonitorManager(NewsStore(api_token="test"))
    manager.twitter.cookies = twitter_cookies
    manager.twitter.scan_all_tiers = AsyncMock(return_value=[])
    manager.twitter.get_pizza_index_signals = AsyncMock(return_value=[])

    def source(name: str, state: str) -> AsyncMock:
        async def fetch(*_args):
            manager.global_mon._record(name, state)
            return []

        return AsyncMock(side_effect=fetch)

    manager.global_mon.fetch_gdelt_signals = source("gdelt", gdelt)
    manager.global_mon.fetch_acled_signals = source("acled", acled)
    return manager


@pytest.mark.asyncio
async def test_total_osint_outage_is_unknown_not_green():
    data = await _manager("failed", "not_configured", None).refresh_monitor_data()
    assert (data["threat_level"], data["threat_score"]) == ("Unknown", None)
    assert data["sources"] == {"twitter": "not_configured", "gdelt": "failed", "acled": "not_configured"}
    assert "no data" in telegram_bot._threat_status(data, "STATUS")

    engine = MarketIntelligence(ai_client=MagicMock())
    assert isinstance(await engine.synthesize_geopolitical_threat(data), SynthesisFailure)
    engine.ai_client.generate_text.assert_not_called()


@pytest.mark.asyncio
async def test_partial_osint_outage_scores_and_names_missing_sources():
    data = await _manager("ok", "failed", None).refresh_monitor_data()
    assert (data["threat_level"], data["threat_score"]) == ("Green", 0)
    assert "No data from: twitter, acled" in telegram_bot._threat_status(data, "STATUS")


@pytest.mark.asyncio
async def test_unknown_level_does_not_reset_the_watchdog():
    context = MagicMock()
    context.application.bot_data = {"news_store": MagicMock(), "previous_threat_level": "YELLOW"}
    manager = MagicMock()
    manager.refresh_monitor_data = AsyncMock(return_value={"threat_level": "Unknown", "threat_score": None})
    with patch("app.core.osint.monitor_manager.MonitorManager", return_value=manager):
        await telegram_bot.flash_alert_watchdog(context)
    assert context.application.bot_data["previous_threat_level"] == "YELLOW"


@pytest.mark.asyncio
async def test_analyze_command_reports_price_and_indicators():
    update, context = MagicMock(), MagicMock()
    update.effective_message.reply_html = AsyncMock()
    update.effective_message.reply_text = AsyncMock()
    context.args = ["gold"]
    history = [{"date": f"2026-01-{d:02d}", "price": float(d)} for d in range(1, 26)]
    with patch("app.bot.telegram_bot.get_historical_prices", return_value=history):
        await telegram_bot.analyze_command(update, context)
    message = update.effective_message.reply_html.await_args.args[0]
    assert "Price: <code>25.00</code>" in message
    assert "SMA 20: <code>15.50</code>" in message
    assert "RSI 14: <code>100.00</code>" in message
