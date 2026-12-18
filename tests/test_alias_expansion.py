# tests/test_alias_expansion.py

import pytest

from app.core.ticker_resolver import get_cached_aliases_display, get_ticker_resolver


@pytest.mark.asyncio
async def test_brand_alias():
    resolver = get_ticker_resolver()
    result = await resolver.resolve("whatsapp")
    assert result["key"] == "META"
    assert result["matched_via"] == "alias"


@pytest.mark.asyncio
async def test_regional_commodity_alias():
    resolver = get_ticker_resolver()
    result = await resolver.resolve("uk oil")
    assert result["key"] == "BRENT"
    assert result["yf"] == "BZ=F"         # Derived from RESOLVED_TABLE
    assert result["matched_via"] == "alias"


@pytest.mark.asyncio
async def test_forex_slang_alias():
    resolver = get_ticker_resolver()
    result = await resolver.resolve("cable")
    assert result["key"] == "GBPUSD"
    assert result["yf"] == "GBPUSD=X"


@pytest.mark.asyncio
async def test_index_alias():
    resolver = get_ticker_resolver()
    result = await resolver.resolve("the dow")
    assert result["key"] == "DJI"


def test_cached_display_content():
    display = get_cached_aliases_display()
    assert "📊 **Supported Market Aliases:**" in display
    assert "• `Uk Oil` ➔ **BRENT**" in display
    assert "• `Whatsapp` ➔ **META**" in display
    assert "• `Cable` ➔ **GBPUSD**" in display


def test_cached_display_is_same_object():
    """Confirms lru_cache returns the identical string object on repeat calls."""
    first_call = get_cached_aliases_display()
    second_call = get_cached_aliases_display()
    assert first_call is second_call
