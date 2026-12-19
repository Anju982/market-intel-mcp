# OSINT Geopolitical Monitor — Gemini CLI Development Prompt

## Role & Objective

You are a senior Python backend engineer extending an existing Telegram intelligence bot.
Your task is to implement a new **OSINT World Monitor** module that tracks geopolitical instability
using unconventional real-time signals. The goal is a "lead time" advantage — detecting
market-moving events before official news confirms them.

The existing codebase has:
- `app/core/intelligence.py` — Gemini-powered analyst engine
- `app/core/nlp_service.py` — NLP cross-referencing utilities
- `app/core/NewsStore.py` — persistent news/signal storage layer
- `app/bot/telegram_bot.py` — Telegram command handler
- `.env` — environment secrets

Do **not** break any existing functionality. All changes must be additive.

---

## Phase 1 — Environment & Storage Scaffolding

### 1.1 Update `.env.example`

Add these new keys:

```
TWITTER_SESSION_COOKIES=        # JSON string of authenticated Twikit session cookies
ACLED_API_KEY=                  # ACLED conflict data API key
ACLED_EMAIL=                    # Registered email for ACLED access
GOOGLE_MAPS_API_KEY=            # For Places busyness / popular times data
MARINE_TRAFFIC_API_KEY=         # AIS vessel data (optional tier)
```

### 1.2 Extend `NewsStore.py` — OSINTBuffer

Add a new storage structure alongside the existing news tables:

```python
# In NewsStore.py

OSINT_BUFFER_TTL_HOURS = 24

class OSINTSignal(TypedDict):
    id: str                    # UUID
    source: str                # "twitter" | "gdelt" | "acled" | "maps" | "marine"
    signal_type: str           # "keyword_spike" | "conflict_event" | "pizza_index" | "port_anomaly"
    region: str                # e.g. "middle_east", "south_asia", "global"
    keywords: list[str]        # matched high-alert keywords
    velocity_pct: float        # % change vs 24h baseline (e.g. 320.0 for 320%)
    threat_points: int         # computed score contribution (0–100)
    raw_snippet: str           # short description, no PII
    timestamp: str             # ISO 8601 UTC
    expires_at: str            # ISO 8601 UTC (timestamp + 24h TTL)

# Methods to implement:
# - add_osint_signal(signal: OSINTSignal) -> None
# - get_active_signals() -> list[OSINTSignal]   (filters by expires_at > now)
# - purge_expired_signals() -> int              (returns count removed)
# - get_signals_by_region(region: str) -> list[OSINTSignal]
```

---

## Phase 2 — Signal Acquisition (`app/core/osint/`)

Create a new directory: `app/core/osint/`

### 2.1 Keyword Library — `keywords.json`

```json
{
  "tier1_critical": [
    "airspace closure", "blackout", "mobilization", "nuclear alert",
    "port blockade", "strait closure", "emergency session", "martial law"
  ],
  "tier2_high": [
    "border crossing", "warships", "missile test", "sanctions",
    "embassy evacuation", "ceasefire collapse", "coup", "assassination"
  ],
  "tier3_watch": [
    "protests", "fuel shortage", "power outage", "internet disruption",
    "currency collapse", "bank run", "troop movement", "naval exercise"
  ],
  "pizza_index_targets": {
    "us_gov": ["pentagon", "white house", "langley", "foggy bottom"],
    "middle_east": ["riyadh", "abu dhabi", "tehran", "tel aviv"],
    "south_asia": ["colombo", "new delhi", "islamabad", "beijing"]
  }
}
```

### 2.2 Twitter/X Scraper — `twitter_scraper.py`

```python
# app/core/osint/twitter_scraper.py

"""
Async scraper using Twikit. No user data is sent externally —
only anonymous keyword search queries are issued.
Jittered polling intervals prevent rate limiting.
"""

import asyncio, json, random, uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from twikit import Client  # pip install twikit

KEYWORDS_PATH = Path(__file__).parent / "keywords.json"

class TwitterOSINTScraper:
    def __init__(self, session_cookies: str):
        self.cookies = json.loads(session_cookies)
        self.client = Client(language="en-US")
        self.keywords = json.loads(KEYWORDS_PATH.read_text())

    async def login(self):
        """Restore session from cookies (no credential exposure)."""
        self.client.set_cookies(self.cookies)

    async def get_keyword_velocity(self, keyword: str, sample_size: int = 50) -> dict:
        """
        Fetch recent tweets for a keyword and estimate velocity.
        Returns: { keyword, count, velocity_pct, sample_snippets }
        """
        tweets = await self.client.search_tweet(keyword, product="Latest", count=sample_size)
        # Velocity logic: compare tweet timestamps in last 30 min vs prior 30 min window
        now = datetime.now(timezone.utc)
        recent = [t for t in tweets if (now - t.created_at).seconds < 1800]
        older  = [t for t in tweets if 1800 <= (now - t.created_at).seconds < 3600]
        velocity = ((len(recent) - len(older)) / max(len(older), 1)) * 100
        return {
            "keyword": keyword,
            "recent_count": len(recent),
            "velocity_pct": round(velocity, 1),
            "snippets": [t.text[:120] for t in recent[:3]]
        }

    async def scan_all_tiers(self) -> list[dict]:
        """
        Scan tier1 + tier2 keywords. Return signals where velocity >= 100%.
        Uses jittered sleep between requests to avoid rate limits.
        """
        signals = []
        all_keywords = (
            self.keywords["tier1_critical"] +
            self.keywords["tier2_high"]
        )
        for kw in all_keywords:
            await asyncio.sleep(random.uniform(4.0, 9.0))  # jitter
            result = await self.get_keyword_velocity(kw)
            if result["velocity_pct"] >= 100:
                tier = "tier1" if kw in self.keywords["tier1_critical"] else "tier2"
                threat_pts = min(100, int(result["velocity_pct"] / 3)) if tier == "tier1" else min(60, int(result["velocity_pct"] / 5))
                signals.append({
                    "id": str(uuid.uuid4()),
                    "source": "twitter",
                    "signal_type": "keyword_spike",
                    "region": "global",
                    "keywords": [kw],
                    "velocity_pct": result["velocity_pct"],
                    "threat_points": threat_pts,
                    "raw_snippet": "; ".join(result["snippets"]),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "expires_at": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
                })
        return signals

    async def get_pizza_index_signals(self) -> list[dict]:
        """
        Check late-night activity spikes at government/diplomatic hubs.
        Searches for location + food delivery + time-of-day context.
        """
        signals = []
        current_hour_utc = datetime.now(timezone.utc).hour
        is_late_night = current_hour_utc in range(22, 24) or current_hour_utc in range(0, 5)

        if not is_late_night:
            return []

        for region, locations in self.keywords["pizza_index_targets"].items():
            for location in locations:
                await asyncio.sleep(random.uniform(5.0, 12.0))
                query = f"near:{location} food delivery late night OR (lights on midnight OR \"working late\")"
                result = await self.get_keyword_velocity(query, sample_size=20)
                if result["velocity_pct"] >= 150:
                    signals.append({
                        "id": str(uuid.uuid4()),
                        "source": "twitter",
                        "signal_type": "pizza_index",
                        "region": region,
                        "keywords": [location],
                        "velocity_pct": result["velocity_pct"],
                        "threat_points": min(80, int(result["velocity_pct"] / 2)),
                        "raw_snippet": f"Late-night activity spike near {location}: {result['snippets'][0] if result['snippets'] else ''}",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
                    })
        return signals
```

### 2.3 GDELT/ACLED Client — `conflict_apis.py`

```python
# app/core/osint/conflict_apis.py

import httpx, os, uuid
from datetime import datetime, timezone, timedelta

class ConflictDataClient:

    async def fetch_gdelt_events(self, query: str = "conflict OR protest OR military", top_n: int = 10) -> list[dict]:
        """
        GDELT GKG (Global Knowledge Graph) — no API key required.
        Fetches recent high-goldstein-scale events.
        """
        url = "https://api.gdeltproject.org/api/v2/doc/doc"
        params = {
            "query": query,
            "mode": "artlist",
            "maxrecords": top_n,
            "format": "json",
            "timespan": "4h"
        }
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            articles = resp.json().get("articles", [])

        signals = []
        for article in articles:
            signals.append({
                "id": str(uuid.uuid4()),
                "source": "gdelt",
                "signal_type": "conflict_event",
                "region": article.get("sourcecountry", "global").lower().replace(" ", "_"),
                "keywords": [article.get("title", "")[:60]],
                "velocity_pct": 0.0,
                "threat_points": 40,
                "raw_snippet": article.get("title", "")[:200],
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "expires_at": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
            })
        return signals

    async def fetch_acled_events(self, region: str = "Middle East", days_back: int = 1) -> list[dict]:
        """
        ACLED API — requires ACLED_API_KEY and ACLED_EMAIL in env.
        Fetches recent political violence and protest events.
        """
        api_key = os.getenv("ACLED_API_KEY")
        email = os.getenv("ACLED_EMAIL")
        if not api_key or not email:
            return []

        from datetime import date, timedelta as td
        since = (date.today() - td(days=days_back)).isoformat()
        url = "https://api.acleddata.com/acled/read"
        params = {
            "key": api_key,
            "email": email,
            "region": region,
            "event_date": since,
            "event_date_where": ">=",
            "limit": 20,
            "fields": "event_date|event_type|country|location|fatalities|notes",
            "format": "json"
        }
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            events = resp.json().get("data", [])

        signals = []
        for ev in events:
            fatalities = int(ev.get("fatalities", 0))
            threat_pts = min(100, 20 + fatalities * 3)
            signals.append({
                "id": str(uuid.uuid4()),
                "source": "acled",
                "signal_type": "conflict_event",
                "region": ev.get("country", "unknown").lower().replace(" ", "_"),
                "keywords": [ev.get("event_type", "")],
                "velocity_pct": 0.0,
                "threat_points": threat_pts,
                "raw_snippet": f"{ev.get('event_type')} in {ev.get('location')}, {ev.get('country')}: {ev.get('notes', '')[:120]}",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "expires_at": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
            })
        return signals
```

### 2.4 Orchestrator — `osint_engine.py`

```python
# app/core/osint/osint_engine.py

import asyncio, os
from .twitter_scraper import TwitterOSINTScraper
from .conflict_apis import ConflictDataClient
from app.core.NewsStore import add_osint_signal, get_active_signals, purge_expired_signals

async def run_osint_cycle():
    """
    Master ingestion cycle. Run as a background task every 15–30 min.
    Returns aggregated list of new signals added in this cycle.
    """
    purge_expired_signals()
    new_signals = []

    # Twitter / X signals
    cookies = os.getenv("TWITTER_SESSION_COOKIES")
    if cookies:
        scraper = TwitterOSINTScraper(cookies)
        await scraper.login()
        twitter_signals = await scraper.scan_all_tiers()
        pizza_signals = await scraper.get_pizza_index_signals()
        new_signals.extend(twitter_signals + pizza_signals)

    # Conflict data
    conflict_client = ConflictDataClient()
    gdelt_signals = await conflict_client.fetch_gdelt_events()
    acled_me = await conflict_client.fetch_acled_events("Middle East")
    acled_sa = await conflict_client.fetch_acled_events("South Asia")
    new_signals.extend(gdelt_signals + acled_me + acled_sa)

    for signal in new_signals:
        add_osint_signal(signal)

    return new_signals
```

---

## Phase 3 — Analysis Integration (`app/core/intelligence.py`)

### 3.1 Threat Scoring Function

Add this to `intelligence.py`:

```python
# app/core/intelligence.py (additions)

from app.core.NewsStore import get_active_signals

THREAT_LEVELS = {
    "GREEN":  (0,   39,  "Nominal — no significant anomalies detected"),
    "YELLOW": (40,  64,  "Elevated — monitor closely, potential precursor signals"),
    "RED":    (65,  84,  "High — multiple corroborating signals, market-moving risk"),
    "BLACK":  (85, 100,  "Critical — extreme signal convergence, immediate impact likely"),
}

def compute_threat_score() -> dict:
    """
    Aggregate OSINTBuffer signals into a single composite threat score (0–100).
    Returns: { score, level, color, description, top_signals }
    """
    signals = get_active_signals()
    if not signals:
        return {"score": 0, "level": "GREEN", "color": "🟢", "description": THREAT_LEVELS["GREEN"][2], "top_signals": []}

    # Weight: tier1 twitter > acled fatalities > gdelt > pizza_index > tier2 twitter
    source_weights = {"twitter": 1.0, "acled": 1.2, "gdelt": 0.8, "maps": 0.7, "marine": 0.6}
    weighted_scores = []
    for s in signals:
        w = source_weights.get(s["source"], 1.0)
        weighted_scores.append(s["threat_points"] * w)

    composite = min(100, int(sum(sorted(weighted_scores, reverse=True)[:5]) / 5))
    level = next(k for k, (lo, hi, _) in THREAT_LEVELS.items() if lo <= composite <= hi)
    color_map = {"GREEN": "🟢", "YELLOW": "🟡", "RED": "🔴", "BLACK": "⚫"}
    top_signals = sorted(signals, key=lambda x: x["threat_points"], reverse=True)[:3]

    return {
        "score": composite,
        "level": level,
        "color": color_map[level],
        "description": THREAT_LEVELS[level][2],
        "top_signals": top_signals
    }
```

### 3.2 Updated ANALYST_PROMPT

Modify the existing `ANALYST_PROMPT` constant to include OSINT context:

```python
ANALYST_PROMPT = """
You are an elite geopolitical-financial intelligence analyst serving clients in
Sri Lanka (SL) and the UAE. Your analysis integrates:
1. Traditional financial data (Finnhub, market feeds)
2. OSINT early-warning signals (Twitter velocity, conflict data, unconventional indicators)

## OSINT Signal Buffer (HIGH PRIORITY — EARLY WARNING)
{osint_signal_context}

## Standard Market Context
{market_context}

## Task
Synthesize ALL available signals. OSINT data represents pre-news intelligence —
weight it as a leading indicator, not confirmation. If OSINT signals contradict
official market calm, flag the divergence explicitly.

Output format (Markdown, mobile-optimised, Telegram-safe):
- **Threat Level**: [level] [emoji]
- **Key Anomalies**: [top 3 unconventional signals, 1 line each]
- **Market Verdict**: [exactly 2 sentences on SL and UAE market impact]
- **Confidence**: [High/Medium/Low] — [one-line rationale]
"""
```

---

## Phase 4 — Telegram Bot Interface

### 4.1 New Command Handlers

Add to `telegram_bot.py`:

```python
# app/bot/telegram_bot.py (additions)

from app.core.intelligence import compute_threat_score, generate_osint_report
from app.core.osint.osint_engine import run_osint_cycle

@bot.message_handler(commands=["monitor"])
async def handle_monitor(message):
    """Returns current threat level + top anomalies + macro verdict."""
    await bot.reply_to(message, "⏳ Scanning global signals...")
    threat = compute_threat_score()
    report = await generate_osint_report(threat)
    await bot.reply_to(message, report, parse_mode="Markdown")

@bot.message_handler(commands=["world"])
async def handle_world(message):
    """Full global situational awareness digest."""
    await bot.reply_to(message, "⏳ Compiling world monitor...")
    threat = compute_threat_score()
    report = await generate_osint_report(threat, full_digest=True)
    await bot.reply_to(message, report, parse_mode="Markdown")

async def flash_alert_watchdog(bot_instance, check_interval_seconds=300):
    """
    Background coroutine: checks if threat level jumped to RED/BLACK
    within the last 60 minutes. Auto-pushes FLASH ALERT to all subscribers.
    """
    previous_level = "GREEN"
    alert_chat_ids = []  # Populate from your subscriber list / config

    while True:
        await asyncio.sleep(check_interval_seconds)
        await run_osint_cycle()
        threat = compute_threat_score()
        current_level = threat["level"]

        if previous_level in ("GREEN", "YELLOW") and current_level in ("RED", "BLACK"):
            msg = (
                f"🚨 *FLASH ALERT — THREAT ESCALATION*\n\n"
                f"{threat['color']} *{current_level}* | Score: {threat['score']}/100\n\n"
                f"{threat['description']}\n\n"
                f"*Top signals:*\n"
                + "\n".join(f"• {s['raw_snippet'][:80]}" for s in threat["top_signals"])
                + "\n\n_Use /monitor for full analysis_"
            )
            for chat_id in alert_chat_ids:
                await bot_instance.send_message(chat_id, msg, parse_mode="Markdown")

        previous_level = current_level
```

---

## Technical Constraints (Non-Negotiable)

| Constraint | Requirement |
|------------|-------------|
| Privacy | No user data sent to external APIs — only anonymous keyword queries |
| Rate limiting | All scrapers use `random.uniform(4.0, 12.0)` jitter between requests |
| Output format | Markdown only — no HTML, no inline keyboards for OSINT outputs |
| Mobile readability | Max line length ~60 chars for Telegram mobile |
| TTL | All OSINT signals expire after 24 hours automatically |
| Secrets | All API keys in `.env` — never hardcoded |
| Error handling | All external API calls wrapped in try/except; failures logged, not raised |
| Additive only | No modification of existing bot commands or intelligence flows |

---

## Dependency Additions (`requirements.txt`)

```
twikit>=2.0.0
httpx>=0.27.0
```

---

## Suggested Gemini CLI Workflow

1. Read `app/core/NewsStore.py` → implement OSINTBuffer additions
2. Create `app/core/osint/` directory with `__init__.py`, `keywords.json`, `twitter_scraper.py`, `conflict_apis.py`, `osint_engine.py`
3. Read `app/core/intelligence.py` → append threat scoring + updated prompt
4. Read `app/bot/telegram_bot.py` → append new command handlers + watchdog
5. Update `.env.example`
6. Update `requirements.txt`
7. Run `python -m pytest tests/` to verify no regressions

---

*Spec version: 1.0 | Target: Gemini CLI integration into existing Telegram bot*
