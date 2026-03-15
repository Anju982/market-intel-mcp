# yfinance Integration Guide — Telegram Bot

> **Toolchain:** Python · yfinance · python-telegram-bot · Gemini CLI  
> **Purpose:** Structured reference for implementing financial data features in a Telegram bot using the `yfinance` library.  
> **Bot:** Integriti Market Bot — existing handlers in `handlers.py`

---

## Table of Contents

1. [Market Data & Price Action](#1-market-data--price-action)
2. [Corporate Fundamentals](#2-corporate-fundamentals)
3. [Analyst Metrics & Sentiment](#3-analyst-metrics--sentiment)
4. [Advanced Discovery](#4-advanced-discovery)
5. [Technical Implementation Table](#5-technical-implementation-table)
6. [Telegram Bot Command Mapping](#6-telegram-bot-command-mapping)
7. [Quick-Start Code Snippets](#7-quick-start-code-snippets)
8. [Integration with Existing Bot Handlers](#8-integration-with-existing-bot-handlers)
9. [Official Documentation References](#9-official-documentation-references)

---

## 1. Market Data & Price Action

> **Bot Commands:** `/price`, `/track`, `/watchlist`

### 1.1 Real-time & Historical OHLCV

| Field        | Value                                          |
|--------------|------------------------------------------------|
| **Endpoint** | `Ticker.history(period="1d", interval="1m")`   |
| **Returns**  | DataFrame — Open, High, Low, Close, Volume     |
| **Use case** | Charting, live price updates, candlestick data |

```python
import yfinance as yf

ticker = yf.Ticker("AAPL")
df = ticker.history(period="1d", interval="1m")
latest_price = df["Close"].iloc[-1]
```

**Supported `period` values:** `1d`, `5d`, `1mo`, `3mo`, `6mo`, `1y`, `2y`, `5y`, `10y`, `ytd`, `max`  
**Supported `interval` values:** `1m`, `2m`, `5m`, `15m`, `30m`, `60m`, `90m`, `1h`, `1d`, `5d`, `1wk`, `1mo`, `3mo`

---

### 1.2 Live Metadata (`fast_info`)

| Field        | Value                                                                         |
|--------------|-------------------------------------------------------------------------------|
| **Endpoint** | `Ticker.fast_info`                                                            |
| **Returns**  | Low-latency object with key price/market fields                               |
| **Use case** | `/price` command — instant snapshot without heavy API call                    |

**Key attributes:**

| Attribute          | Description               |
|--------------------|---------------------------|
| `last_price`       | Most recent trade price   |
| `previous_close`   | Prior session close       |
| `market_cap`       | Total market capitalisation |
| `currency`         | Trading currency (e.g. USD) |
| `exchange`         | Exchange code             |
| `shares`           | Shares outstanding        |

```python
info = ticker.fast_info
print(f"Price: {info.last_price} {info.currency}")
print(f"Prev Close: {info.previous_close}")
print(f"Market Cap: {info.market_cap:,.0f}")
```

---

### 1.3 Multi-Ticker Batch Downloads

| Field        | Value                                              |
|--------------|----------------------------------------------------|
| **Endpoint** | `yf.download("AAPL MSFT TSLA", ...)`               |
| **Returns**  | Multi-level DataFrame keyed by ticker              |
| **Use case** | Refresh an entire `/watchlist` in a single call    |

```python
tickers = "AAPL MSFT TSLA GOOGL"
data = yf.download(tickers, period="1d", interval="1m", group_by="ticker")

for symbol in tickers.split():
    close = data[symbol]["Close"].iloc[-1]
    print(f"{symbol}: {close:.2f}")
```

---

### 1.4 Exchange Calendars

| Field        | Value                                                  |
|--------------|--------------------------------------------------------|
| **Endpoint** | `Ticker.calendar`                                      |
| **Returns**  | Dict with upcoming earnings dates and dividend dates   |
| **Use case** | `/events` command — notify users of upcoming actions   |

```python
cal = ticker.calendar
print(cal)
# Example keys: 'Earnings Date', 'Dividend Date', 'Ex-Dividend Date'
```

---

## 2. Corporate Fundamentals

> **Bot Commands:** `/deepdive`, `/financials`, `/summary`

### 2.1 Financial Statements

| Statement        | Endpoint                       | Formats            |
|------------------|--------------------------------|--------------------|
| Income Statement | `Ticker.income_stmt`           | Annual & Quarterly |
| Balance Sheet    | `Ticker.balance_sheet`         | Annual & Quarterly |
| Cash Flow        | `Ticker.cashflow`              | Annual & Quarterly |

```python
# Annual (default)
income = ticker.income_stmt

# Quarterly
income_q  = ticker.quarterly_income_stmt
balance_q = ticker.quarterly_balance_sheet
cashflow_q = ticker.quarterly_cashflow
```

---

### 2.2 Shareholder Analysis

| Endpoint                       | Description                                    |
|--------------------------------|------------------------------------------------|
| `Ticker.major_holders`         | Breakdown: insiders, institutions, float       |
| `Ticker.institutional_holders` | Top institutional investors with % held        |

```python
print(ticker.major_holders)
print(ticker.institutional_holders.head(10))
```

---

### 2.3 Corporate Actions

| Endpoint           | Description                                    |
|--------------------|------------------------------------------------|
| `Ticker.dividends` | Historical dividend payouts (date-indexed)     |
| `Ticker.splits`    | Historical stock splits                        |

```python
# Last 5 dividends for Telegram message
recent_divs = ticker.dividends.tail(5)

for date, amount in recent_divs.items():
    print(f"{date.strftime('%Y-%m-%d')}: ${amount:.4f}")
```

---

## 3. Analyst Metrics & Sentiment

> **Bot Commands:** `/target`, `/sentiment`, `/esg`

### 3.1 Analyst Recommendations

| Field        | Value                                                             |
|--------------|-------------------------------------------------------------------|
| **Endpoint** | `Ticker.recommendations`                                          |
| **Returns**  | DataFrame — firm, period, strongBuy, buy, hold, sell, strongSell  |
| **Use case** | `/sentiment` — consensus rating trend                             |

```python
recs   = ticker.recommendations
latest = recs.iloc[-1] if not recs.empty else None
```

---

### 3.2 Earnings Estimates

| Field        | Value                                                       |
|--------------|-------------------------------------------------------------|
| **Endpoint** | `Ticker.earnings_estimate`                                  |
| **Returns**  | Projected EPS and revenue for current/next quarter & year   |
| **Use case** | `/target` — forward-looking growth indicators               |

```python
print(ticker.earnings_estimate)
print(ticker.revenue_estimate)   # Complementary endpoint
```

---

### 3.3 Sustainability (ESG) Scores

| Field        | Value                                                       |
|--------------|-------------------------------------------------------------|
| **Endpoint** | `Ticker.sustainability`                                     |
| **Returns**  | Environmental, Social, Governance scores + controversy      |
| **Use case** | `/esg` — for ESG-focused investors                          |

```python
esg = ticker.sustainability
if esg is not None:
    print(esg[["Value"]].to_string())
```

---

### 3.4 News Integration

| Field        | Value                                                                        |
|--------------|------------------------------------------------------------------------------|
| **Endpoint** | `Ticker.news`                                                                |
| **Returns**  | List of dicts — `title`, `link`, `publisher`, `providerPublishTime`          |
| **Use case** | `/news AAPL` — latest headlines with Markdown links                          |

```python
news = ticker.news[:5]   # Latest 5 articles

# Format for Telegram (Markdown)
for article in news:
    title = article.get("title", "No title")
    url   = article.get("link", "#")
    print(f"• [{title}]({url})")
```

---

## 4. Advanced Discovery

> **Bot Commands:** `/movers`, `/options`, `/lookup`

### 4.1 Equity Screeners

| Field        | Value                                                       |
|--------------|-------------------------------------------------------------|
| **Module**   | `yf.Screener`                                               |
| **Presets**  | `most_actives`, `gainers`, `losers`, `undervalued_growth_stocks` |
| **Use case** | `/movers` — top gainers/losers leaderboard                  |

```python
from yfinance import Screener

s = Screener()
s.set_predefined_body("most_actives")
result = s.response

quotes = result.get("quotes", [])
for q in quotes[:10]:
    symbol = q.get("symbol")
    change = q.get("regularMarketChangePercent", 0)
    print(f"{symbol}: {change:+.2f}%")
```

**Available preset keys:**

- `most_actives`
- `gainers`
- `losers`
- `undervalued_growth_stocks`
- `undervalued_large_caps`
- `aggressive_small_caps`
- `growth_technology_stocks`

---

### 4.2 Options Chains

| Field        | Value                                                       |
|--------------|-------------------------------------------------------------|
| **Endpoint** | `Ticker.option_chain(date='YYYY-MM-DD')`                    |
| **Returns**  | `.calls` and `.puts` DataFrames with full Greeks            |
| **Use case** | `/options AAPL` — strikes, IV, OI for calls & puts          |

```python
# Get available expiry dates first
expirations = ticker.options   # Tuple of date strings

# Fetch chain for nearest expiry
chain = ticker.option_chain(expirations[0])
calls = chain.calls[["strike", "lastPrice", "impliedVolatility", "openInterest"]]
puts  = chain.puts[["strike",  "lastPrice", "impliedVolatility", "openInterest"]]
```

---

### 4.3 Search / Ticker Lookup

| Field        | Value                                                       |
|--------------|-------------------------------------------------------------|
| **Module**   | `yf.Search`                                                 |
| **Returns**  | Matching tickers, names, exchange info                      |
| **Use case** | `/lookup Apple` → resolves to `AAPL`                        |

```python
from yfinance import Search

results = Search("Apple Inc").quotes
for r in results[:3]:
    print(f"{r.get('symbol')}: {r.get('shortname')} ({r.get('exchange')})")
```

---

## 5. Technical Implementation Table

| Feature Category    | Primary Endpoint                        | Recommended Payload                    | Bot Command         |
|---------------------|-----------------------------------------|----------------------------------------|---------------------|
| Price Action        | `Ticker.history()`                      | `period="1d"`, `interval="1m"`         | `/price`, `/track`  |
| Quick Info          | `Ticker.fast_info`                      | Dictionary attribute mapping           | `/price`            |
| Batch Watchlist     | `yf.download(tickers, ...)`             | Space-separated ticker string          | `/watchlist`        |
| Exchange Calendar   | `Ticker.calendar`                       | Raw dict output                        | `/events`           |
| Income Statement    | `Ticker.income_stmt`                    | Top 4 rows (annual)                    | `/financials`       |
| Balance Sheet       | `Ticker.balance_sheet`                  | Top 4 rows (annual)                    | `/deepdive`         |
| Cash Flow           | `Ticker.cashflow`                       | Top 4 rows (annual)                    | `/deepdive`         |
| Major Holders       | `Ticker.major_holders`                  | Full DataFrame                         | `/holders`          |
| Dividends           | `Ticker.dividends`                      | Last 5 entries                         | `/dividend`         |
| Stock Splits        | `Ticker.splits`                         | Full history                           | `/splits`           |
| Recommendations     | `Ticker.recommendations`                | Latest row (consensus)                 | `/sentiment`        |
| Earnings Estimate   | `Ticker.earnings_estimate`              | Current + next quarter                 | `/target`           |
| ESG Scores          | `Ticker.sustainability`                 | Full score table                       | `/esg`              |
| News                | `Ticker.news`                           | Top 5, Markdown link formatting        | `/news`             |
| Equity Screener     | `yf.Screener` (predefined body)         | `most_actives` / `gainers` preset      | `/movers`           |
| Options Chain       | `Ticker.option_chain(date)`             | Nearest expiry, calls & puts           | `/options`          |
| Ticker Lookup       | `yf.Search(query).quotes`               | First 3 matches                        | `/lookup`           |

---

## 6. Telegram Bot Command Mapping

```
/price      <TICKER>   → fast_info snapshot
/track      <TICKER>   → history(period="1d", interval="1m") loop
/watchlist             → yf.download(batch tickers)
/events     <TICKER>   → calendar (earnings + dividend dates)
/financials <TICKER>   → income_stmt + cashflow summary
/deepdive   <TICKER>   → balance_sheet + major_holders
/dividend   <TICKER>   → dividends (last 5)
/sentiment  <TICKER>   → recommendations (latest)
/target     <TICKER>   → earnings_estimate + revenue_estimate
/esg        <TICKER>   → sustainability scores
/news       <TICKER>   → news (top 5, Markdown links)
/movers                → Screener gainers / most_actives
/options    <TICKER>   → option_chain (nearest expiry)
/lookup     <QUERY>    → Search().quotes → resolve ticker
```

---

## 7. Quick-Start Code Snippets

### Install

```bash
pip install yfinance python-telegram-bot
```

### Minimal `/price` Handler

```python
from telegram import Update
from telegram.ext import ContextTypes
import yfinance as yf

async def price_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: /price <TICKER>")
        return

    symbol = context.args[0].upper()
    ticker = yf.Ticker(symbol)
    info   = ticker.fast_info

    msg = (
        f"📈 *{symbol}*\n"
        f"Price: `{info.last_price:.2f} {info.currency}`\n"
        f"Prev Close: `{info.previous_close:.2f}`\n"
        f"Market Cap: `{info.market_cap / 1e9:.2f}B`"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")
```

### Minimal `/news` Handler

```python
async def news_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    symbol   = context.args[0].upper()
    ticker   = yf.Ticker(symbol)
    articles = ticker.news[:5]

    lines = [f"📰 *Latest news for {symbol}*\n"]
    for a in articles:
        title = a.get("title", "No title")
        url   = a.get("link", "#")
        lines.append(f"• [{title}]({url})")

    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")
```

### Minimal `/movers` Handler

```python
from yfinance import Screener

async def movers_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = Screener()
    s.set_predefined_body("gainers")
    quotes = s.response.get("quotes", [])[:10]

    lines = ["🚀 *Top Gainers Today*\n"]
    for q in quotes:
        sym    = q.get("symbol", "?")
        change = q.get("regularMarketChangePercent", 0)
        price  = q.get("regularMarketPrice", 0)
        lines.append(f"`{sym:<6}` {price:.2f}  `{change:+.2f}%`")

    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")
```

---

> **Notes for Gemini CLI development:**
> - All `yfinance` endpoints return **pandas DataFrames or dicts** — convert with `.to_dict()` or `.to_string()` before sending to Telegram.
> - Use `parse_mode="HTML"` (consistent with existing handlers) for formatted output.
> - Wrap all `yf.*` calls in `try/except` — tickers may be invalid or data temporarily unavailable.
> - Rate-limit heavy endpoints (`history`, `option_chain`) using `python-telegram-bot`'s job queue or a simple `asyncio.sleep()`.

---

## 8. Integration with Existing Bot Handlers

> This section maps new yfinance features **directly onto the existing handler patterns** in `handlers.py`.  
> All new handlers must follow the same conventions already in use: `get_ticker_resolver()`, `loop.run_in_executor()`, `reply_html()`, and `html.escape()`.

---

### 8.1 Architecture Conventions (from existing code)

Before adding any new handler, follow these patterns already established in `handlers.py`:

#### ✅ Always use `get_ticker_resolver()` first

Every command that accepts a `<symbol>` argument must resolve it before any API call:

```python
resolver   = get_ticker_resolver()
resolution = await resolver.resolve(context.args[0])

if not resolution["key"]:
    await update.effective_message.reply_text(f"❓ Could not resolve '{context.args[0]}'.")
    return

actual_symbol = resolution["display"]
yahoo_ticker  = resolution["yf"]   # ← always pass this to yf.Ticker()
```

> ⚠️ Never pass `context.args[0]` raw into `yf.Ticker()`. Always use `resolution["yf"]`.

---

#### ✅ Always run yfinance calls in `run_in_executor`

`yfinance` is synchronous. Running it directly in an async handler **blocks the event loop**. Match the pattern used in `price_command`, `intel_command`, and `analyze_command`:

```python
loop = asyncio.get_running_loop()

def fetch_yf_data():
    t = yf.Ticker(yahoo_ticker)
    return t.some_endpoint   # synchronous call

result = await loop.run_in_executor(None, fetch_yf_data)
```

---

#### ✅ Use `reply_html()` with `html.escape()` — not Markdown

All existing handlers use `parse_mode='HTML'` via `reply_html()`. New handlers must match this — **do not switch to Markdown**:

```python
# ✅ Correct — matches existing style
value = html.escape(str(some_data))
await update.effective_message.reply_html(f"<b>Label:</b> <code>{value}</code>")

# ❌ Wrong — inconsistent with existing handlers
await update.effective_message.reply_text(f"*Label:* `{value}`", parse_mode="Markdown")
```

---

### 8.2 Extending `/price` — Add % Change & Market Cap

The existing `price_command` already fetches `fast_info`. Extend the reply block (the `── 3. Reply ──` section) to surface more fields **without touching the Finnhub/Yahoo fallback logic**:

```python
# Inside price_command, replace the reply block only:
if price is not None:
    fi = yf.Ticker(yahoo_ticker).fast_info   # already fetched above — reuse if cached

    prev_close = getattr(fi, "previous_close", None)
    mkt_cap    = getattr(fi, "market_cap", None)
    currency   = getattr(fi, "currency", "")

    change_pct = ((price - prev_close) / prev_close * 100) if prev_close else None
    arrow      = "🟢" if (change_pct or 0) >= 0 else "🔴"
    change_str = f"{arrow} <code>{change_pct:+.2f}%</code>" if change_pct else "N/A"
    cap_str    = f"<code>{mkt_cap / 1e9:.2f}B {currency}</code>" if mkt_cap else "N/A"

    source_line = "⚡ <i>Finnhub (live)</i>" if source == "Finnhub" else "📡 <i>Yahoo Finance (fallback)</i>"
    await update.effective_message.reply_html(
        f"<b>📊 ═══ {actual_symbol} ═══</b>\n"
        f"💰 Price: <code>{price:.4f} {currency}</code>\n"
        f"📉 Change: {change_str}\n"
        f"🏦 Mkt Cap: {cap_str}\n"
        f"{source_line}"
    )
```

> **Safety:** This only modifies the reply string. The Finnhub → Yahoo fallback chain above it is untouched.

---

### 8.3 Extending `/news` — Add Per-Ticker yfinance Headlines

The existing `news_command` uses `news_store` (your internal feed). Add a **yfinance fallback** for when a ticker symbol is passed as an argument:

```python
async def news_command(update: Update, context: ContextTypes.DEFAULT_TYPE):

    # ── NEW: if a ticker is provided, fetch ticker-specific news ──────────
    if context.args:
        resolver   = get_ticker_resolver()
        resolution = await resolver.resolve(context.args[0])

        if resolution["key"]:
            yahoo_ticker  = resolution["yf"]
            actual_symbol = resolution["display"]

            loop = asyncio.get_running_loop()
            articles = await loop.run_in_executor(
                None, lambda: yf.Ticker(yahoo_ticker).news[:5]
            )

            msg = f"<b>📰 ═══ NEWS: {actual_symbol} ═══</b>\n\n"
            for a in articles:
                title = html.escape(a.get("title", "No title"))
                url   = a.get("link", "#")
                pub   = html.escape(a.get("publisher", ""))
                msg  += f"• <a href='{url}'>{title}</a>\n"
                msg  += f"  <i>{pub}</i>\n\n"

            await update.effective_message.reply_html(msg, disable_web_page_preview=True)
            return  # ← exits before the existing news_store path

    # ── EXISTING: general market news from news_store (unchanged) ─────────
    news_store = context.application.bot_data.get("news_store")
    if not news_store:
        await update.effective_message.reply_text("News system offline.")
        return
    # ... rest of existing code unchanged ...
```

> **Safety:** The existing `news_store` path only runs when no ticker argument is given. No existing behaviour changes.

---

### 8.4 New `/calendar` Command — Earnings & Dividend Dates

Plug directly into the existing resolver pattern used by `intel_command`:

```python
async def calendar_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /calendar <symbol>")
        return

    resolver   = get_ticker_resolver()
    resolution = await resolver.resolve(context.args[0])

    if not resolution["key"]:
        await update.effective_message.reply_text(f"❓ Could not resolve '{context.args[0]}'.")
        return

    actual_symbol = resolution["display"]
    yahoo_ticker  = resolution["yf"]

    await update.effective_message.reply_text(f"📅 Fetching calendar for {actual_symbol}...")

    try:
        loop = asyncio.get_running_loop()
        cal  = await loop.run_in_executor(None, lambda: yf.Ticker(yahoo_ticker).calendar)

        if not cal:
            await update.effective_message.reply_text("No calendar data available.")
            return

        def fmt_date(val):
            if isinstance(val, list) and val:
                val = val[0]
            return html.escape(str(val)) if val else "N/A"

        msg = (
            f"<b>📅 ═══ CALENDAR: {actual_symbol} ═══</b>\n\n"
            f"📢 Earnings Date:      <code>{fmt_date(cal.get('Earnings Date'))}</code>\n"
            f"💵 Dividend Date:      <code>{fmt_date(cal.get('Dividend Date'))}</code>\n"
            f"📌 Ex-Dividend Date:   <code>{fmt_date(cal.get('Ex-Dividend Date'))}</code>\n"
        )
        await update.effective_message.reply_html(msg)

    except Exception as e:
        await update.effective_message.reply_text(f"Calendar error: {str(e)}")
```

**Register in your app builder:**
```python
app.add_handler(CommandHandler("calendar", calendar_command))
```

---

### 8.5 New `/dividends` Command — Historical Payouts

Follows the same executor + resolver pattern as `analyze_command`:

```python
async def dividends_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /dividends <symbol>")
        return

    resolver   = get_ticker_resolver()
    resolution = await resolver.resolve(context.args[0])

    if not resolution["key"]:
        await update.effective_message.reply_text(f"❓ Could not resolve '{context.args[0]}'.")
        return

    actual_symbol = resolution["display"]
    yahoo_ticker  = resolution["yf"]

    try:
        loop = asyncio.get_running_loop()
        divs = await loop.run_in_executor(
            None, lambda: yf.Ticker(yahoo_ticker).dividends.tail(5)
        )

        if divs.empty:
            await update.effective_message.reply_text(f"No dividend history for {actual_symbol}.")
            return

        lines = [f"<b>💵 ═══ DIVIDENDS: {actual_symbol} ═══</b>\n"]
        for date, amount in divs.items():
            lines.append(f"• <code>{date.strftime('%Y-%m-%d')}</code>  →  <code>${amount:.4f}</code>")

        await update.effective_message.reply_html("\n".join(lines))

    except Exception as e:
        await update.effective_message.reply_text(f"Dividends error: {str(e)}")
```

---

### 8.6 New `/sentiment` Command — Analyst Recommendations

Extends the `intel_command` approach with a dedicated lighter endpoint:

```python
async def sentiment_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Usage: /sentiment <symbol>")
        return

    resolver   = get_ticker_resolver()
    resolution = await resolver.resolve(context.args[0])

    if not resolution["key"]:
        await update.effective_message.reply_text(f"❓ Could not resolve '{context.args[0]}'.")
        return

    actual_symbol = resolution["display"]
    yahoo_ticker  = resolution["yf"]

    try:
        loop = asyncio.get_running_loop()
        recs = await loop.run_in_executor(
            None, lambda: yf.Ticker(yahoo_ticker).recommendations
        )

        if recs is None or recs.empty:
            await update.effective_message.reply_text(f"No analyst data for {actual_symbol}.")
            return

        latest = recs.iloc[-1]
        strong_buy = int(latest.get("strongBuy", 0))
        buy        = int(latest.get("buy", 0))
        hold       = int(latest.get("hold", 0))
        sell       = int(latest.get("sell", 0))
        strong_sell= int(latest.get("strongSell", 0))
        total      = strong_buy + buy + hold + sell + strong_sell or 1

        msg = (
            f"<b>📊 ═══ ANALYST SENTIMENT: {actual_symbol} ═══</b>\n\n"
            f"✅ Strong Buy:  <code>{strong_buy}</code>  ({strong_buy/total*100:.0f}%)\n"
            f"🟢 Buy:         <code>{buy}</code>  ({buy/total*100:.0f}%)\n"
            f"⚖️ Hold:        <code>{hold}</code>  ({hold/total*100:.0f}%)\n"
            f"🔴 Sell:        <code>{sell}</code>  ({sell/total*100:.0f}%)\n"
            f"🛑 Strong Sell: <code>{strong_sell}</code>  ({strong_sell/total*100:.0f}%)\n"
        )
        await update.effective_message.reply_html(msg)

    except Exception as e:
        await update.effective_message.reply_text(f"Sentiment error: {str(e)}")
```

---

### 8.7 Updating `/start` & `/help` — Register New Commands

Add the new commands to the existing `start_command` message string:

```python
# In start_command — append to the existing Commands block:
message = (
    f"Hi {user}! Welcome to the Commodity Price Tracker Bot.\n\n"
    "Commands:\n"
    "/price <symbol>      - Get real-time data\n"
    "/news [symbol]       - Market news (optional: ticker-specific)\n"   # ← updated
    "/intel <symbol>      - Market Intelligence report\n"
    "/analyze <symbol>    - Technical analysis summary\n"
    "/vision <symbol>     - AI Visual analysis (chart + reasoning)\n"
    "/chart <symbol>      - Historical price chart with technicals\n"
    "/chat <symbol> <q>   - Chat about a specific asset\n"
    "/resolve <query>     - Check how the bot interprets a symbol\n"
    "/calendar <symbol>   - Upcoming earnings & dividend dates\n"   # ← new
    "/dividends <symbol>  - Historical dividend payouts\n"          # ← new
    "/sentiment <symbol>  - Analyst buy/sell/hold ratings\n"        # ← new
    "/help                - Show all commands"
)
```

---

### 8.8 Handler Registration — Add to App Builder

In whichever file calls `ApplicationBuilder` (likely `main.py` or `bot.py`), add alongside existing handlers:

```python
from app.telegram.handlers import (
    # ... existing imports ...
    calendar_command,
    dividends_command,
    sentiment_command,
)

app.add_handler(CommandHandler("calendar",  calendar_command))
app.add_handler(CommandHandler("dividends", dividends_command))
app.add_handler(CommandHandler("sentiment", sentiment_command))
```

---

### 8.9 Safe Integration Checklist

Before deploying any new handler, verify:

- [ ] Symbol resolved via `get_ticker_resolver()` before any `yf.*` call
- [ ] yfinance call wrapped in `loop.run_in_executor(None, lambda: ...)`
- [ ] All user-visible strings passed through `html.escape()`
- [ ] Reply uses `reply_html()` not `reply_text(..., parse_mode="Markdown")`
- [ ] `try/except Exception` wraps the entire data-fetch block
- [ ] New command added to `/start` and `/help` message string
- [ ] Handler registered in app builder with `CommandHandler`

---

## 9. Official Documentation References

### 9.1 yfinance

| Resource | URL |
|----------|-----|
| GitHub Repository | https://github.com/ranaroussi/yfinance |
| PyPI Package | https://pypi.org/project/yfinance/ |
| `Ticker` API Reference | https://ranaroussi.github.io/yfinance/reference/api/ticker.html |
| `Screener` Reference | https://ranaroussi.github.io/yfinance/reference/api/screener.html |
| `Search` Reference | https://ranaroussi.github.io/yfinance/reference/api/search.html |
| `download()` Reference | https://ranaroussi.github.io/yfinance/reference/api/download.html |
| Community Wiki | https://github.com/ranaroussi/yfinance/wiki |

**Key yfinance pages for this bot:**

- `fast_info` attributes → `Ticker` reference above, `FastInfo` section
- `history()` parameters → `Ticker.history` reference
- Screener preset keys → `Screener` reference, `set_predefined_body` section

---

### 9.2 python-telegram-bot

| Resource | URL |
|----------|-----|
| Official Documentation | https://docs.python-telegram-bot.org |
| API Reference (v21) | https://docs.python-telegram-bot.org/en/stable/telegram.html |
| `Update` class | https://docs.python-telegram-bot.org/en/stable/telegram.update.html |
| `ContextTypes` | https://docs.python-telegram-bot.org/en/stable/telegram.ext.contexttypes.html |
| `CommandHandler` | https://docs.python-telegram-bot.org/en/stable/telegram.ext.commandhandler.html |
| `ApplicationBuilder` | https://docs.python-telegram-bot.org/en/stable/telegram.ext.applicationbuilder.html |
| `bot_data` / `JobQueue` | https://docs.python-telegram-bot.org/en/stable/telegram.ext.application.html |
| HTML Formatting Guide | https://core.telegram.org/bots/api#html-style |
| Examples Repository | https://github.com/python-telegram-bot/python-telegram-bot/tree/master/examples |

**Key pages for this bot's patterns:**

- `reply_html()` → `Message` class reference
- `run_in_executor` pattern → [PTB wiki: Asyncio](https://github.com/python-telegram-bot/python-telegram-bot/wiki/Frequently-Asked-Questions#what-do-i-do-if-my-bot-is-crashing)
- `disable_web_page_preview` (used in `news_command`) → `Message.reply_html` params
- `bot_data` store (used for `ws_manager`, `price_store`, `news_store`) → `Application` reference

---

### 9.3 Gemini CLI

| Resource | URL |
|----------|-----|
| Gemini CLI GitHub | https://github.com/google-gemini/gemini-cli |
| Getting Started | https://github.com/google-gemini/gemini-cli#getting-started |
| Configuration Reference | https://github.com/google-gemini/gemini-cli#configuration |
| Gemini API Docs | https://ai.google.dev/gemini-api/docs |
| Gemini Models Reference | https://ai.google.dev/gemini-api/docs/models |
| Prompt Engineering Guide | https://ai.google.dev/gemini-api/docs/prompting-intro |

**Prompting tips for this codebase with Gemini CLI:**

```
# Give Gemini CLI full context on the existing pattern before asking it to add a command:

"In handlers.py, every command follows this pattern:
1. resolver = get_ticker_resolver(); resolution = await resolver.resolve(args[0])
2. yf calls inside loop.run_in_executor(None, lambda: ...)
3. reply_html() with html.escape() for all dynamic strings

Add a /financials command using ticker.income_stmt that follows this exact pattern."
```

---

### 9.4 Supporting Libraries Used in This Bot

| Library | Docs URL | Used For |
|---------|----------|----------|
| `pandas` | https://pandas.pydata.org/docs/ | DataFrame ops on `history()`, `income_stmt`, etc. |
| `asyncio` | https://docs.python.org/3/library/asyncio.html | `run_in_executor` for sync yfinance calls |
| `html` (stdlib) | https://docs.python.org/3/library/html.html | `html.escape()` for safe HTML replies |
| `python-dateutil` | https://dateutil.readthedocs.io | Date parsing in calendar/dividend handlers |
