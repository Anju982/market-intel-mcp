from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest

from app.core.synergy_provider import SynergyDataProvider


def _fake_history(days: int = 25) -> list[dict]:
    now = datetime.now()
    return [{"date": (now - timedelta(days=d)).isoformat(), "price": 100.0 + d} for d in range(days, 0, -1)]


@pytest.mark.asyncio
async def test_technical_block_populated_when_no_news_found():
    """A symbol with no recent news must still report price/SMA data —
    news availability and technical data are unrelated signals."""
    provider = SynergyDataProvider()
    provider.api_key = None  # force the yfinance-news fallback path

    with (
        patch("app.core.synergy_provider.yf_core.get_ticker_news", return_value=[]),
        patch("app.core.synergy_provider.get_historical_prices", return_value=_fake_history()),
    ):
        data = await provider.get_synergy_data(symbol="AAPL")

    assert data["articles"] == []
    assert data["consensus_score"] is None
    assert data["technical"] != {}
    assert data["technical"]["price"] is not None


@pytest.mark.asyncio
async def test_consensus_score_is_none_not_zero_when_no_articles():
    provider = SynergyDataProvider()
    provider.api_key = None

    with (
        patch("app.core.synergy_provider.yf_core.get_ticker_news", return_value=[]),
        patch("app.core.synergy_provider.get_historical_prices", return_value=[]),
    ):
        data = await provider.get_synergy_data(symbol="AAPL")

    assert data["consensus_score"] is None
    assert data["technical"] == {}


@pytest.mark.asyncio
async def test_technical_block_still_populated_with_enriched_articles():
    provider = SynergyDataProvider()
    provider.api_key = None
    articles = [{"title": "Oil prices surge on OPEC cuts", "url": "https://example.com/1", "publisher": "Reuters"}]

    provider.nlp.analyze = AsyncMock(return_value=({"label": "positive", "score": 0.9}, "Energy"))

    with (
        patch("app.core.synergy_provider.yf_core.get_ticker_news", return_value=articles),
        patch("app.core.synergy_provider.get_historical_prices", return_value=_fake_history()),
    ):
        data = await provider.get_synergy_data(symbol="CL=F")

    assert data["technical"]["price"] is not None
    assert data["consensus_score"] == pytest.approx(0.9)


@pytest.mark.asyncio
async def test_news_is_returned_unenriched_without_an_ollama_key(monkeypatch):
    monkeypatch.setenv("OLLAMA_API_KEY", "")
    provider = SynergyDataProvider()
    provider.api_key = None

    with (
        patch("app.core.synergy_provider.yf_core.get_ticker_news", return_value=[{"title": "Oil surges"}]),
        patch("app.core.synergy_provider.get_historical_prices", return_value=_fake_history()),
    ):
        data = await provider.get_synergy_data(symbol="CL=F")

    assert [(a["title"], a["enriched"]) for a in data["articles"]] == [("Oil surges", False)]
    assert data["consensus_score"] is None
    assert data["technical"] != {}
    assert "OLLAMA_API_KEY is not configured" in data["warning"]
