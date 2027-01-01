"""Regression tests for MCP tools that returned wrong or misleading answers."""

import json
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.intelligence import MarketIntelligence, SynthesisFailure
from app.core.synergy_provider import SynergyDataProvider
from app.core.ticker_resolver import TickerResolver, _derive_tickers
from app.mcp.tools import call_mcp_tool


def _resolver(quotes: list[dict] | Exception) -> tuple[TickerResolver, MagicMock]:
    """A resolver with no cache or AI, plus a stand-in for yfinance.Search."""
    resolver = TickerResolver(ai_client=MagicMock())
    resolver.cache = MagicMock()
    resolver.cache.get_l1.return_value = None
    search = MagicMock(side_effect=quotes) if isinstance(quotes, Exception) else MagicMock()
    if not isinstance(quotes, Exception):
        search.return_value.quotes = quotes
    return resolver, search


@pytest.mark.parametrize(
    ("query", "quotes", "expected_yf"),
    [
        ("shopify", [{"symbol": "SHOP", "typeDisp": "Equity"}], "SHOP"),
        ("airbus", [{"symbol": "AIR.PA", "typeDisp": "Equity"}], "AIR.PA"),
        ("SHOPIFY", [{"symbol": "SHOP", "typeDisp": "Equity"}], "SHOP"),
        ("ripplenet", [{"symbol": "XRP-USD", "typeDisp": "Cryptocurrency"}], "XRP-USD"),
        ("russel2k", [{"symbol": "^RUT", "typeDisp": "Index"}], "^RUT"),
        # An exact symbol match wins over Yahoo's ranking.
        ("sony", [{"symbol": "6758.T"}, {"symbol": "SONY"}], "SONY"),
    ],
)
@pytest.mark.asyncio
async def test_bare_words_are_looked_up(query, quotes, expected_yf):
    resolver, search = _resolver(quotes)
    with patch("app.core.ticker_resolver.yf.Search", search):
        result = await resolver.resolve(query)
    assert result["yf"] == expected_yf
    assert result["matched_via"] == "dynamic_search"


@pytest.mark.parametrize(
    ("query", "quotes"),
    [
        # Typed as a ticker: never swapped for a different instrument.
        ("ZZZQ", [{"symbol": "OTHER"}]),
        ("zzzq", []),
        ("zzzq", RuntimeError("search down")),
    ],
)
@pytest.mark.asyncio
async def test_unconfirmed_symbol_is_literal_and_not_cached(query, quotes):
    resolver, search = _resolver(quotes)
    with patch("app.core.ticker_resolver.yf.Search", search):
        result = await resolver.resolve(query)
    assert (result["yf"], result["confidence"]) == ("ZZZQ", "low")
    assert not resolver.l1_cache
    resolver.cache.store.assert_not_called()


def test_six_letter_names_are_not_currency_pairs():
    assert _derive_tickers("AIRBUS")["yf"] == "AIRBUS"
    assert _derive_tickers("GBPJPY")["yf"] == "GBPJPY=X"


def _gold_resolver() -> MagicMock:
    resolver = MagicMock()
    resolver.resolve = AsyncMock(return_value={"key": "GOLD", "display": "XAUUSD", "yf": "GC=F", "fh": ""})
    return resolver


async def _call_intelligence(report: str, quote: dict) -> tuple[str, bool, AsyncMock]:
    engine = MagicMock()
    engine.ai_client.provider = "ollama"
    engine.ai_client.active_model = "model"
    engine.synthesize_market_view = AsyncMock(return_value=report)
    with (
        patch("app.mcp.tools.get_ticker_resolver", return_value=_gold_resolver()),
        patch("app.mcp.tools.get_intelligence_engine", return_value=engine),
        patch("app.mcp.tools.get_historical_prices", return_value=[]),
        patch("app.mcp.tools.yf_core.get_ticker_info", return_value=quote),
    ):
        content, is_error = await call_mcp_tool("get_market_intelligence", {"query": "gold"})
    return content[0]["text"], is_error, engine.synthesize_market_view


@pytest.mark.asyncio
async def test_intelligence_receives_live_quote():
    text, is_error, synthesize = await _call_intelligence("[TLDR] fine", {"last_price": 2650.5, "currency": "USD"})
    assert not is_error
    assert synthesize.await_args.args[2]["price"] == 2650.5
    assert "warning" not in json.loads(text)


@pytest.mark.asyncio
async def test_intelligence_warns_without_quote():
    text, is_error, _ = await _call_intelligence("[TLDR] fine", {})
    assert not is_error
    assert "without a live price" in json.loads(text)["warning"]


@pytest.mark.asyncio
async def test_failed_report_is_an_error():
    text, is_error, _ = await _call_intelligence(SynthesisFailure("Error synthesizing intelligence: 401"), {})
    assert is_error
    assert "401" in text


@pytest.mark.asyncio
async def test_engine_marks_provider_errors():
    ai_client = MagicMock()
    ai_client.is_configured.return_value = True
    ai_client.generate_text = AsyncMock(side_effect=RuntimeError("401"))
    engine = MarketIntelligence(ai_client=ai_client)
    engine.get_search_signals = AsyncMock(return_value=[])
    assert isinstance(await engine.synthesize_market_view("GOLD", "Commodities", {}), SynthesisFailure)
    assert isinstance(await engine.synthesize_geopolitical_threat({}), SynthesisFailure)


@pytest.mark.asyncio
async def test_failed_threat_brief_is_reported_beside_the_data():
    engine = MagicMock()
    engine.synthesize_geopolitical_threat = AsyncMock(return_value=SynthesisFailure("no key"))
    manager = MagicMock()
    manager.get_latest_monitor_data = AsyncMock(return_value={"threat_level": "Yellow", "signals": []})
    with (
        patch("app.mcp.tools.get_intelligence_engine", return_value=engine),
        patch("app.core.osint.monitor_manager.MonitorManager", return_value=manager),
    ):
        content, is_error = await call_mcp_tool("get_osint_threat_assessment", {}, news_store=MagicMock())
    payload = json.loads(content[0]["text"])
    assert not is_error
    assert (payload["ai_brief"], payload["ai_brief_error"]) == (None, "no key")


@pytest.mark.asyncio
async def test_failed_vision_analysis_is_an_error_but_keeps_chart(tmp_path):
    chart = tmp_path / "chart.png"
    chart.write_bytes(b"png")
    agent = MagicMock()
    agent.generate_chart_image = AsyncMock(return_value=str(chart))
    agent.analyze_chart = AsyncMock(return_value={"error": "model unavailable"})
    engine = MagicMock()
    engine.get_search_signals = AsyncMock(return_value=[])
    history = [{"date": f"2026-01-{d:02d}", "open": 1, "high": 2, "low": 1, "price": d} for d in range(1, 26)]
    with (
        patch("app.mcp.tools.get_ticker_resolver", return_value=_gold_resolver()),
        patch("app.mcp.tools.get_vision_agent", return_value=agent),
        patch("app.mcp.tools.get_intelligence_engine", return_value=engine),
        patch("app.mcp.tools.get_historical_prices", return_value=history),
    ):
        content, is_error = await call_mcp_tool("generate_chart_and_vision", {"query": "gold"})
    assert is_error
    assert [block["type"] for block in content] == ["text", "image"]


@pytest.mark.asyncio
async def test_screener_outage_is_an_error():
    with patch("app.core.yfinance.yf.screen", side_effect=RuntimeError("down")):
        content, is_error = await call_mcp_tool("get_top_movers", {})
    assert is_error
    assert "down" in content[0]["text"]


@pytest.mark.parametrize(
    ("labels", "expected_score", "expected_failures"),
    [
        (["error", "error"], None, 2),
        (["positive", "error"], 0.8, 1),
        (["neutral", "neutral"], 0.0, 0),
    ],
)
@pytest.mark.asyncio
async def test_sentiment_outage_is_not_neutral(labels, expected_score, expected_failures):
    provider = SynergyDataProvider()
    provider.api_key = None
    provider.nlp.get_sentiment = AsyncMock(side_effect=[{"label": label, "score": 0.8} for label in labels])
    provider.nlp.categorize_news = AsyncMock(return_value="General")
    history = [{"date": (datetime.now() - timedelta(days=d)).isoformat(), "price": 100.0} for d in range(25, 0, -1)]
    with (
        patch("app.core.synergy_provider.yf_core.get_ticker_news", return_value=[{"title": "a"}, {"title": "b"}]),
        patch("app.core.synergy_provider.get_historical_prices", return_value=history),
    ):
        data = await provider.get_synergy_data(symbol="AAPL")
    assert data["consensus_score"] == expected_score
    assert ("warning" in data) == bool(expected_failures)
    if expected_failures:
        assert f"{expected_failures} of 2" in data["warning"]
