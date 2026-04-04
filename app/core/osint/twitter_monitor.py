import asyncio
import random
import logging
import json
import os
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Optional
from twikit import Client

logger = logging.getLogger(__name__)

class TwitterMonitor:
    """
    Scraper engine for monitoring X/Twitter signals using twikit.
    Includes rate-limit mitigation via jittered requests.
    """
    def __init__(self, cookies: Optional[str] = None):
        self.client = Client('en-US')
        self.cookies = cookies or os.getenv("TWITTER_SESSION_COOKIES")
        self.last_run = None
        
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

    async def search_with_jitter(self, query: str, count: int = 10) -> List:
        """Searches for tweets with a random delay to prevent IP bans."""
        delay = random.uniform(2.0, 5.0)
        logger.info(f"TwitterMonitor: Searching for '{query}' (delaying {delay:.1f}s)...")
        await asyncio.sleep(delay)
        
        try:
            tweets = await self.client.search_tweet(query, product='Latest')
            return tweets[:count]
        except Exception as e:
            logger.error(f"TwitterMonitor: Search failed for '{query}': {e}")
            return []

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
                    tweet_dt = created_at if isinstance(created_at, datetime) else datetime.fromisoformat(created_at.replace('Z', '+00:00'))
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

    async def monitor_government_hubs(self, locations: List[Dict]) -> List[Dict]:
        """
        Monitors activity near specific coordinates to detect 'Pizza Index' style anomalies.
        """
        results = []
        for loc in locations:
            name = loc.get("name")
            coords = loc.get("coords")
            if not coords: continue
            
            # Search for "pizza" or "delivery" near coordinates in the last 24 hours
            since_date = (datetime.now(timezone.utc) - timedelta(days=1)).strftime('%Y-%m-%d')
            query = f"(pizza OR delivery) geocode:{coords[0]},{coords[1]},5km since:{since_date}"
            tweets = await self.search_with_jitter(query, count=5)
            
            if tweets:
                results.append({
                    "location": name,
                    "signal": "Unusual late-night food activity detected" if len(tweets) > 2 else "Normal activity",
                    "tweet_count": len(tweets),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                })
        return results
