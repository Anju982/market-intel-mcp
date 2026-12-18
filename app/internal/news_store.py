from datetime import datetime, timezone, timedelta
from typing import List, Dict, Optional, TypedDict
import asyncio
import logging
import json
import os

from app.core.news import fetch_commodity_news_async

logger = logging.getLogger(__name__)

MAX_ARTICLES = 50

class OSINTSignal(TypedDict):
    id: str                    # UUID
    source: str                # "twitter" | "gdelt" | "acled" | "maps" | "marine"
    signal_type: str           # "keyword_spike" | "conflict_event" | "pizza_index" | "port_anomaly"
    region: str                # e.g. "middle_east", "south_asia", "global"
    keywords: List[str]        # matched high-alert keywords
    velocity_pct: float        # % change vs 24h baseline (e.g. 320.0 for 320%)
    threat_points: int         # computed score contribution (0–100)
    raw_snippet: str           # short description, no PII
    timestamp: str             # ISO 8601 UTC
    expires_at: str            # ISO 8601 UTC (timestamp + 24h TTL)

class NewsStore:
    """
    In-memory store for market news articles.
    Optimized for memory usage and asyncio concurrency.
    """
    def __init__(self, api_token: str):
        self.fetch_lock = asyncio.Lock()
        self.last_scraped_at: Optional[str] = None
        self.articles: Dict[str, dict] = {}
        self.api_token = api_token
        self.osint_buffer: Dict[str, any] = {
            "threat_level": "GREEN",
            "threat_score": 0,
            "signals": [],
            "last_updated": None
        }
        self.subscribers_file = "data/subscribers.json"
        self._ensure_subscribers_file()

    def _ensure_subscribers_file(self):
        """Ensures the data directory and subscribers file exist."""
        if not os.path.exists("data"):
            os.makedirs("data")
        if not os.path.exists(self.subscribers_file):
            try:
                with open(self.subscribers_file, 'w') as f:
                    json.dump([], f)
            except Exception as e:
                logger.error(f"Failed to create subscribers file: {e}")

    def add_subscriber(self, chat_id: int):
        """Adds a new subscriber chat ID to the persistent list."""
        subs = self.get_subscribers()
        if chat_id not in subs:
            subs.append(chat_id)
            try:
                with open(self.subscribers_file, 'w') as f:
                    json.dump(subs, f)
                logger.info(f"Added new subscriber: {chat_id}")
            except Exception as e:
                logger.error(f"Failed to save subscriber {chat_id}: {e}")

    def get_subscribers(self) -> List[int]:
        """Returns the list of subscriber chat IDs."""
        try:
            if os.path.exists(self.subscribers_file):
                with open(self.subscribers_file, 'r') as f:
                    return json.load(f)
            return []
        except Exception as e:
            logger.error(f"Failed to read subscribers: {e}")
            return []

    def update_osint_buffer(self, signals: List[OSINTSignal], threat_level: str = "GREEN", threat_score: int = 0):
        """Updates the OSINT signal buffer with new telemetry."""
        self.osint_buffer = {
            "threat_level": threat_level,
            "threat_score": threat_score,
            "signals": signals,
            "last_updated": datetime.now(timezone.utc)
        }
        logger.info(f"OSINTBuffer updated: {len(signals)} signals, Threat: {threat_level} ({threat_score})")

    def purge_expired_signals(self) -> int:
        """Removes expired signals from the buffer. Returns count removed."""
        now = datetime.now(timezone.utc)
        initial_count = len(self.osint_buffer["signals"])
        
        valid_signals = []
        for s in self.osint_buffer["signals"]:
            try:
                # Handle potential ISO format with Z or offsets
                expires_str = s.get("expires_at", "")
                if not expires_str: continue
                
                expires_at = datetime.fromisoformat(expires_str.replace("Z", "+00:00"))
                if expires_at.tzinfo is None:
                    expires_at = expires_at.replace(tzinfo=timezone.utc)
                    
                if expires_at > now:
                    valid_signals.append(s)
            except (ValueError, KeyError) as e:
                logger.warning(f"Error parsing expiry for signal {s.get('id')}: {e}")
                continue
        
        self.osint_buffer["signals"] = valid_signals
        removed = initial_count - len(valid_signals)
        if removed > 0:
            logger.info(f"Purged {removed} expired OSINT signals.")
        return removed

    def get_active_signals(self) -> List[OSINTSignal]:
        """Returns all non-expired signals from the buffer."""
        self.purge_expired_signals()
        return self.osint_buffer["signals"]

    def get_signals_by_region(self, region: str) -> List[OSINTSignal]:
        """Filters active signals by region."""
        signals = self.get_active_signals()
        return [s for s in signals if s.get("region") == region]

    def get_osint_data(self) -> dict:
        """Returns current OSINT telemetry."""
        return self.osint_buffer

    def get_news_since(self, since_timestamp: Optional[str] = None) -> dict:
        """
        Returns cached news since the given timestamp.
        """
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(hours=48)
        
        try:
            if since_timestamp:
                target_since = datetime.fromisoformat(since_timestamp.replace("Z", "+00:00"))
                if target_since.tzinfo is None:
                    target_since = target_since.replace(tzinfo=timezone.utc)
                if target_since < cutoff:
                    target_since = cutoff
            else:
                target_since = cutoff
        except Exception:
            target_since = cutoff

        result = []
        for art in self.articles.values():
            pub_str = art.get('published_at')
            if not pub_str: continue
            try:
                pub_dt = datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
                if pub_dt.tzinfo is None:
                    pub_dt = pub_dt.replace(tzinfo=timezone.utc)
                if pub_dt > target_since:
                    result.append(art)
            except ValueError:
                continue
        
        result.sort(key=lambda x: x.get('published_at', ''), reverse=True)
        return {
            "items": result,
            "scraped_at": self.last_scraped_at or now.isoformat()
        }

    async def update_news(self):
        """Async method to fetch and update news articles."""
        async with self.fetch_lock:
            try:
                # Use current last_scraped_at or 48h ago
                since = self.last_scraped_at
                if not since:
                    since = (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()
                
                new_articles = await fetch_commodity_news_async(
                    api_token=self.api_token,
                    since_timestamp=since
                )
                
                if not new_articles:
                    return

                for article in new_articles:
                    article_id = article.get('uuid') or article.get('url')
                    if article_id and article_id not in self.articles:
                        self.articles[article_id] = article
                
                # Update last_scraped_at
                all_published = [
                    datetime.fromisoformat(a['published_at'].replace("Z", "+00:00")) 
                    for a in self.articles.values() if a.get('published_at')
                ]
                if all_published:
                    self.last_scraped_at = max(all_published).isoformat()
                
                # --- Optimization: Limit memory usage ---
                if len(self.articles) > MAX_ARTICLES:
                    # Sort articles by date and keep latest
                    sorted_articles = sorted(
                        self.articles.items(),
                        key=lambda x: x[1].get('published_at', ''),
                        reverse=True
                    )
                    self.articles = dict(sorted_articles[:MAX_ARTICLES])

                logger.info(f"NewsStore updated with {len(new_articles)} new articles. Total: {len(self.articles)}")
            except Exception as e:
                logger.error(f"Error updating news in NewsStore: {e}")
