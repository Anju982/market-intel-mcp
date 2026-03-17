# Ticker Resolver — Alias Expansion & Cached Display

## Implementation Guide for Gemini CLI

> **Objective:** Add static alias resolution to `app/core/ticker_resolver.py` so queries like `"whatsapp"` or `"uk oil"` instantly map to canonical tickers without hitting the LLM or vector search pipeline. Then expose a cached, sorted alias list via a `/aliases` Telegram bot command.

---

## Step 1 — Pre-Implementation Blocker Check

Before writing any code, verify this in `app/core/ticker_resolver.py`:

- Open `normalize_input(text: str)` and confirm it **does not strip interior spaces**.
- Input `"uk oil"` must remain two separate words after normalization for the dictionary key to match.
- If the function collapses spaces (e.g., `"ukoil"`), fix it before proceeding.

---

## Step 2 — Expand `ALIAS_RULES` in `app/core/ticker_resolver.py`

Inject the following dictionary into the existing `ALIAS_RULES`. All keys must be **strictly lowercase**.

```python
# app/core/ticker_resolver.py

NEW_ALIASES = {

    # Corporate / Brands
    "whatsapp":     "META",
    "instagram":    "META",
    "fb":           "META",
    "macintosh":    "AAPL",
    "iphone":       "AAPL",
    "tim cook":     "AAPL",
    "youtube":      "GOOGL",
    "waymo":        "GOOGL",
    "spacex":       "TSLA",
    "x.com":        "TSLA",
    "twitter":      "TSLA",

    # Regional Commodities
    "uk oil":           "BRENT",
    "north sea oil":    "BRENT",
    "us oil":           "CRUDE",
    "texas light":      "CRUDE",

    # Forex Slang
    "cable":    "GBPUSD",
    "fiber":    "EURUSD",
    "ninja":    "USDJPY",

    # Indices
    "the dow":      "DJI",
    "blue chips":   "DJI",
    "tech 100":     "NDX",
}

ALIAS_RULES.update(NEW_ALIASES)
```

**Rules:**

- `ALIAS_RULES` is **Step 1** in the resolution pipeline — it overrides LLM and vector cache lookups.
- Every canonical key (e.g., `BRENT`, `CRUDE`, `GBPUSD`) must already exist in `RESOLVED_TABLE` so that `_derive_tickers()` can populate the `yf`, `fmp`, etc. fields correctly.

---

## Step 3 — Add Cached Display Function in `app/core/ticker_resolver.py`

Append this function to the same file. `lru_cache(maxsize=1)` means the sorted list is built **exactly once** per runtime — all subsequent calls return the cached string at O(1) cost.

```python
# app/core/ticker_resolver.py

from functools import lru_cache

@lru_cache(maxsize=1)
def get_cached_aliases_display() -> str:
    """
    Generates and caches a markdown-formatted, alphabetically sorted
    list of all entries in ALIAS_RULES. Executes only once per runtime.
    """
    sorted_aliases = sorted(ALIAS_RULES.items())

    lines = ["📊 **Supported Market Aliases:**\n"]
    for alias, ticker in sorted_aliases:
        lines.append(f"• `{alias.title()}` ➔ **{ticker}**")

    return "\n".join(lines)
```

---

## Step 4 — Register `/aliases` Command in `app/bot/telegram_bot.py`

Import the cached function and wire it to a bot command. Adjust the decorator to match your framework (shown below for **aiogram**).

```python
# app/bot/telegram_bot.py

from app.core.ticker_resolver import get_cached_aliases_display

@router.message(Command("aliases"))
async def show_aliases_command(message: types.Message):
    """
    Returns the pre-cached, alphabetically sorted alias list to the user.
    """
    alias_text = get_cached_aliases_display()
    await message.answer(alias_text, parse_mode="Markdown")
```

**What the user sees when they send `/aliases`:**

```
📊 Supported Market Aliases:

• `Blue Chips` ➔ **DJI**
• `Cable` ➔ **GBPUSD**
• `Fb` ➔ **META**
• `Fiber` ➔ **EURUSD**
• `Iphone` ➔ **AAPL**
• `Instagram` ➔ **META**
• `Ninja` ➔ **USDJPY**
• `North Sea Oil` ➔ **BRENT**
• `Spacex` ➔ **TSLA**
• `Tech 100` ➔ **NDX**
• `The Dow` ➔ **DJI**
• `Tim Cook` ➔ **AAPL**
• `Twitter` ➔ **TSLA**
• `Uk Oil` ➔ **BRENT**
• `Us Oil` ➔ **CRUDE**
• `Waymo` ➔ **GOOGL**
• `Whatsapp` ➔ **META**
• `X.Com` ➔ **TSLA**
• `Youtube` ➔ **GOOGL**
```

---

## Step 5 — Validation Tests

Create `tests/test_alias_expansion.py` with the following test suite:

```python
# tests/test_alias_expansion.py

import pytest
from app.core.ticker_resolver import get_ticker_resolver, get_cached_aliases_display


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
```

---

## Step 6 — Run Validation

```bash
pytest tests/test_alias_expansion.py -v
```

Expected output:

```
PASSED tests/test_alias_expansion.py::test_brand_alias
PASSED tests/test_alias_expansion.py::test_regional_commodity_alias
PASSED tests/test_alias_expansion.py::test_forex_slang_alias
PASSED tests/test_alias_expansion.py::test_index_alias
PASSED tests/test_alias_expansion.py::test_cached_display_content
PASSED tests/test_alias_expansion.py::test_cached_display_is_same_object
```

---

## Summary of Rules for Future Alias Additions

| Rule         | Detail                                                                                    |
| ------------ | ----------------------------------------------------------------------------------------- |
| Key format   | Always lowercase, spaces preserved (e.g., `"uk oil"`)                                     |
| Value format | Always uppercase canonical key (e.g., `"BRENT"`)                                          |
| Prerequisite | Canonical key must exist in `RESOLVED_TABLE`                                              |
| Priority     | `ALIAS_RULES` fires before LLM and vector search                                          |
| Cache        | `get_cached_aliases_display()` auto-updates on next cold start when new aliases are added |
