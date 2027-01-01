import asyncio
import json
import logging
import os
import random
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from twikit import Client

logger = logging.getLogger(__name__)

KEYWORDS_PATH = Path(__file__).parent / "keywords.json"


class TwitterMonitor:
    """
    Scraper engine for monitoring X/Twitter signals using twikit.
    Includes rate-limit mitigation via jittered requests.
    """

    def __init__(self, cookies: str | None = None):
        self.client = Client("en-US")
        self.cookies = cookies or os.getenv("TWITTER_SESSION_COOKIES")
        self.last_run = None
        self.searches = 0
        self.failed_searches = 0

        if self.cookies:
            try:
                # Assuming cookies are stored as a JSON string
                cookie_dict = json.loads(self.cookies)
                self.client.set_cookies(cookie_dict)
                logger.info("TwitterMonitor: Session cookies loaded.")
            except Exception as e:
                logger.error(f"TwitterMonitor: Failed to load cookies: {e}")
        else:
            logger.warning("TwitterMonitor: No cookies provided. Search functionality will be limited or restricted.")

    async def search_with_jitter(self, query: str, count: int = 10) -> list:
        """Searches for tweets with a random delay to prevent IP bans."""
        delay = random.uniform(2.0, 5.0)
        logger.info(f"TwitterMonitor: Searching for '{query}' (delaying {delay:.1f}s)...")
        await asyncio.sleep(delay)

        self.searches += 1
        try:
            tweets = await self.client.search_tweet(query, product="Latest")
            return tweets[:count]
        except Exception as e:
            logger.error(f"TwitterMonitor: Search failed for '{query}': {e}")
            self.failed_searches += 1
            return []

    @property
    def status(self) -> str:
        """State since the counters were reset: "ok" means some search got an answer."""
        if not self.cookies:
            return "not_configured"
        return "ok" if self.searches > self.failed_searches else "failed"

    async def get_keyword_velocity(self, keyword: str) -> float:
        """
        Calculates the velocity of a keyword based on recent mentions.
        Returns a score representing the 'spike' in mentions compared to a baseline.
        """
        try:
            # Fetch recent tweets containing the keyword
            tweets = await self.search_with_jitter(keyword, count=20)
            if not tweets:
                return 0.0

            now = datetime.now(timezone.utc)
            recent_count = 0
            very_recent_count = 0

            for tweet in tweets:
                # twikit tweet objects usually have created_at as a string or datetime
                created_at = tweet.created_at
                if isinstance(created_at, str):
                    # Attempt to parse common Twitter date formats if needed
                    pass

                # Assume created_at is a datetime object or can be treated as one
                try:
                    tweet_dt = (
                        created_at
                        if isinstance(created_at, datetime)
                        else datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                    )
                    if tweet_dt.tzinfo is None:
                        tweet_dt = tweet_dt.replace(tzinfo=timezone.utc)

                    if now - tweet_dt < timedelta(hours=1):
                        recent_count += 1
                    if now - tweet_dt < timedelta(minutes=15):
                        very_recent_count += 1
                except Exception:
                    continue

            # Simple velocity score: ratio of mentions in last 15m vs last 1h
            # A score > 0.5 suggests a rapid spike
            return (very_recent_count * 4) / (recent_count + 1)
        except Exception as e:
            logger.error(f"TwitterMonitor: Failed to calculate velocity for {keyword}: {e}")
            return 0.0

    async def get_keyword_velocity_detailed(self, keyword: str, sample_size: int = 50) -> dict:
        """Fetch recent tweets for a keyword and estimate velocity."""
        tweets = await self.search_with_jitter(keyword, count=sample_size)
        now = datetime.now(timezone.utc)

        recent = []
        older = []

        for t in tweets:
            try:
                # twikit tweet objects have created_at as a string in format 'Wed May 22 10:00:00 +0000 2024'
                # or similar. datetime.fromisoformat might not work directly.
                # However, many recent twikit versions return a datetime object.
                created_at = t.created_at
                if isinstance(created_at, str):
                    # Fallback for string format if needed
                    # For now assume it works or handle errors
                    tweet_dt = datetime.strptime(created_at, "%a %b %d %H:%M:%S %z %Y")
                else:
                    tweet_dt = created_at

                if tweet_dt.tzinfo is None:
                    tweet_dt = tweet_dt.replace(tzinfo=timezone.utc)

                age_seconds = (now - tweet_dt).total_seconds()
                if age_seconds < 1800:  # 30 min
                    recent.append(t)
                elif 1800 <= age_seconds < 3600:  # 30-60 min
                    older.append(t)
            except Exception as e:
                logger.debug(f"Error parsing tweet date: {e}")
                continue

        velocity = ((len(recent) - len(older)) / max(len(older), 1)) * 100
        return {
            "keyword": keyword,
            "recent_count": len(recent),
            "velocity_pct": round(velocity, 1),
            "snippets": [t.text[:120] for t in recent[:3]],
        }

    async def scan_all_tiers(self) -> list[dict]:
        """
        Scan tier1 + tier2 keywords. Return signals where velocity >= 100%.
        Uses jittered sleep between requests to avoid rate limits.
        """
        if not os.path.exists(KEYWORDS_PATH):
            return []

        try:
            with open(KEYWORDS_PATH) as f:
                keywords_config = json.load(f)
        except Exception as e:
            logger.error(f"Failed to load keywords for scanning: {e}")
            return []

        signals = []
        all_keywords = keywords_config.get("tier1_critical", []) + keywords_config.get("tier2_high", [])

        for kw in all_keywords:
            result = await self.get_keyword_velocity_detailed(kw)
            if result["velocity_pct"] >= 100:
                tier = "tier1" if kw in keywords_config.get("tier1_critical", []) else "tier2"
                threat_pts = (
                    min(100, int(result["velocity_pct"] / 3))
                    if tier == "tier1"
                    else min(60, int(result["velocity_pct"] / 5))
                )

                signals.append(
                    {
                        "id": str(uuid.uuid4()),
                        "source": "twitter",
                        "signal_type": "keyword_spike",
                        "region": "global",
                        "keywords": [kw],
                        "velocity_pct": result["velocity_pct"],
                        "threat_points": threat_pts,
                        "raw_snippet": "; ".join(result["snippets"]),
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(),
                    }
                )
        return signals

    async def get_pizza_index_signals(self) -> list[dict]:
        """
        Check late-night activity spikes at government/diplomatic hubs.
        Searches for location + food delivery + time-of-day context.
        """
        if not os.path.exists(KEYWORDS_PATH):
            return []

        try:
            with open(KEYWORDS_PATH) as f:
                keywords_config = json.load(f)
        except Exception as e:
            logger.error(f"Failed to load keywords for pizza index: {e}")
            return []

        signals = []
        current_hour_utc = datetime.now(timezone.utc).hour
        # Late night: 22:00 to 05:00 UTC
        is_late_night = current_hour_utc >= 22 or current_hour_utc < 5

        if not is_late_night:
            return []

        targets = keywords_config.get("pizza_index_targets", {})
        for region, locations in targets.items():
            for location in locations:
                query = f'near:{location} food delivery late night OR (lights on midnight OR "working late")'
                result = await self.get_keyword_velocity_detailed(query, sample_size=20)
                if result["velocity_pct"] >= 150:
                    signals.append(
                        {
                            "id": str(uuid.uuid4()),
                            "source": "twitter",
                            "signal_type": "pizza_index",
                            "region": region,
                            "keywords": [location],
                            "velocity_pct": result["velocity_pct"],
                            "threat_points": min(80, int(result["velocity_pct"] / 2)),
                            "raw_snippet": f"Late-night activity spike near {location}: {result['snippets'][0] if result['snippets'] else ''}",
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "expires_at": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(),
                        }
                    )
        return signals

    async def monitor_government_hubs(self, locations: list[dict]) -> list[dict]:
        """
        Monitors activity near specific coordinates to detect 'Pizza Index' style anomalies.
        """
        results = []
        for loc in locations:
            name = loc.get("name")
            coords = loc.get("coords")
            if not coords:
                continue

            # Search for "pizza" or "delivery" near coordinates in the last 24 hours
            since_date = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
            query = f"(pizza OR delivery) geocode:{coords[0]},{coords[1]},5km since:{since_date}"
            tweets = await self.search_with_jitter(query, count=5)

            if tweets:
                results.append(
                    {
                        "location": name,
                        "signal": "Unusual late-night food activity detected" if len(tweets) > 2 else "Normal activity",
                        "tweet_count": len(tweets),
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    }
                )
        return results
