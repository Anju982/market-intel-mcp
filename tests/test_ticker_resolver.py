import os
from unittest.mock import patch

import pytest

from app.core.ticker_cache import TickerCache
from app.core.ticker_resolver import TickerResolver, _derive_tickers


@pytest.mark.asyncio
async def test_alias_rules():
    resolver = TickerResolver()

    test_cases = [
        ("chainlink", "LINK", "LINK-USD"),
        ("polkadot", "DOT", "DOT-USD"),
        ("cardano", "ADA", "ADA-USD"),
        ("natural gas", "NATGAS", "NG=F"),
        ("tsmc", "TSM", "TSM"),
        ("saudi aramco", "2222.SR", "2222.SR"),
        ("ampleforth", "AMPL", "AMPL-USD"),
        ("gold", "GOLD", "GC=F"),
        ("s&p 500", "SPX", "^GSPC"),
    ]

    for user_input, expected_key, expected_yf in test_cases:
        result = await resolver.resolve(user_input)
        assert result["key"] == expected_key
        assert result["yf"] == expected_yf
        assert result["matched_via"] == "alias"


@pytest.mark.asyncio
async def test_dynamic_symbol_shortcut():
    resolver = TickerResolver()

    test_cases = [
        ("TSM", "TSM", "TSM"),
        ("AMPL", "AMPL", "AMPL-USD"),
        ("DOT", "DOT", "DOT-USD"),
        ("ADA", "ADA", "ADA-USD"),
        ("2222.SR", "2222.SR", "2222.SR"),
    ]

    with patch("app.core.ticker_resolver.yf.Search") as search:
        search.return_value.quotes = [{"symbol": "TSM", "typeDisp": "Equity"}]
        for user_input, expected_key, expected_yf in test_cases:
            result = await resolver.resolve(user_input)
            assert result["key"] == expected_key
            assert result["yf"] == expected_yf
            # Can be vector_cache or alias depending on seed data
            assert result["matched_via"] in ["vector_cache", "alias", "dynamic_symbol", "dynamic_search"]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_vector_cache_round_trip():
    # "ampleforth token" matches no alias rule, so the first resolve falls
    # through to the configured LLM provider. Needs real credentials + network.
    resolver = TickerResolver()
    # Ensure cache is clear for this test or use a unique string
    query = "ampleforth token"

    # First call — goes to Gemini or dynamic
    r1 = await resolver.resolve(query)
    assert r1["key"] == "AMPL"

    # Second call — must come from cache
    r2 = await resolver.resolve(query)
    assert r2["matched_via"] == "vector_cache"
    assert r2["key"] == r1["key"]
    assert r2["yf"] == r1["yf"]


@pytest.mark.asyncio
async def test_explicit_ticker_bypasses_fuzzy_vector_cache():
    """An exchange-qualified literal ticker (e.g. a CSE symbol) must resolve
    to itself, never to an unrelated cached ticker the vector search thinks
    is semantically similar. Regression for: resolving "COMB.N0000" (Commercial
    Bank of Ceylon) matched a cached "US COMB" entry via fuzzy search instead
    of being treated as the literal symbol it clearly is."""
    resolver = TickerResolver()

    with patch.object(
        resolver.cache,
        "search",
        return_value={
            "key": "COMB",
            "display": "COMB",
            "yf": "COMB",
            "fh": "COMB",
            "confidence": "high",
            "matched_via": "vector_cache",
        },
    ) as mock_search:
        result = await resolver.resolve("COMB.N0000")

    assert result["key"] == "COMB.N0000"
    assert result["matched_via"] == "dynamic_symbol"
    mock_search.assert_not_called()


@pytest.mark.asyncio
async def test_cse_alias_takes_precedence_over_bare_us_ticker():
    resolver = TickerResolver()
    result = await resolver.resolve("commercial bank of ceylon")
    assert result["key"] == "COMB.N0000"
    assert result["matched_via"] == "alias"


@pytest.mark.asyncio
async def test_vector_cache_fuzzy():
    resolver = TickerResolver()
    # Seed cache
    await resolver.resolve("chainlink crypto")

    # Fuzzy hit
    r = await resolver.resolve("chain link coin")
    assert r["key"] == "LINK"
    assert r["matched_via"] == "vector_cache"


def test_invalidate():
    test_dir = "/tmp/test_cache_resolver"
    # Clean up test cache
    if os.path.exists(test_dir):
        import shutil

        shutil.rmtree(test_dir)
    cache = TickerCache(persist_dir=test_dir)

    cache.store(
        "ampleforth",
        {
            "key": "AMPL",
            "display": "AMPLUSD",
            "yf": "AMPL-USD",
            "fh": "BINANCE:AMPLUSDT",
            "confidence": "high",
            "matched_via": "alias",
        },
    )

    deleted = cache.invalidate("AMPL")
    assert deleted >= 1

    result = cache.search("ampleforth")
    assert result is None


def test_derive_tickers():
    # Crypto
    d1 = _derive_tickers("LINK")
    assert d1["yf"] == "LINK-USD"
    assert d1["fh"] == "BINANCE:LINKUSDT"

    # Forex
    d2 = _derive_tickers("EURUSD")
    assert d2["yf"] == "EURUSD=X"
    assert d2["fh"] == "OANDA:EUR_USD"

    # Equity
    d3 = _derive_tickers("AAPL")
    assert d3["yf"] == "AAPL"
    assert d3["fh"] == "AAPL"

    # Table Match
    d4 = _derive_tickers("GOLD")
    assert d4["yf"] == "GC=F"
