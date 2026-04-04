import asyncio
import logging
import json
import os
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Optional

from app.core.osint.twitter_monitor import TwitterMonitor
from app.core.osint.global_monitor import GlobalMonitor
from app.internal.NewsStore import NewsStore

logger = logging.getLogger(__name__)

class MonitorManager:
    """
    Orchestrates the OSINT monitors and handles Lazy-Fetch caching logic.
    """
    def __init__(self, news_store: NewsStore):
        self.news_store = news_store
        self.twitter = TwitterMonitor()
        self.global_mon = GlobalMonitor()
        self.cache_ttl_minutes = 20
        
        # Load static config
        base_dir = os.path.dirname(__file__)
        self.locations = self._load_json(os.path.join(base_dir, "locations.json"), {"government_hubs": []})
        self.keywords = self._load_json(os.path.join(base_dir, "keywords.json"), {"high_alert": []})

    def _load_json(self, path: str, default: dict) -> dict:
        if os.path.exists(path):
            with open(path, 'r') as f:
                return json.load(f)
        return default

    async def get_latest_monitor_data(self, force_refresh: bool = False) -> dict:
        """
        Returns monitor data from cache if fresh, otherwise triggers a refresh.
        """
        cached_data = self.news_store.get_osint_data()
        last_updated = cached_data.get("last_updated")
        
        if not force_refresh and last_updated:
            if datetime.now(timezone.utc) - last_updated < timedelta(minutes=self.cache_ttl_minutes):
                logger.info("MonitorManager: Returning fresh cached data.")
                return cached_data
        
        return await self.refresh_monitor_data()

    async def refresh_monitor_data(self) -> dict:
        """
        Triggers a full refresh across all OSINT monitors.
        """
        logger.info("MonitorManager: Starting full OSINT refresh...")
        
        # 1. Fetch Twitter Keyword Velocity
        keyword_tasks = [self.twitter.get_keyword_velocity(kw) for kw in self.keywords.get("high_alert", [])]
        velocities = await asyncio.gather(*keyword_tasks)
        keyword_signals = []
        for kw, vel in zip(self.keywords.get("high_alert", []), velocities):
            if vel > 0.3: # Threshold for inclusion
                keyword_signals.append({"type": "Keyword Spike", "keyword": kw, "score": vel})

        # 2. Fetch Pizza Index Anomalies
        pizza_signals = await self.twitter.monitor_government_hubs(self.locations.get("government_hubs", []))
        
        # 3. Fetch Global Alerts (GDELT)
        gdelt_alerts = await self.global_mon.fetch_gdelt_alerts()
        
        # 4. Calculate Threat Level
        total_score = self._calculate_threat_score(keyword_signals, pizza_signals, gdelt_alerts)
        threat_level = self._map_score_to_level(total_score)
        
        # 5. Compile Signals
        all_signals = keyword_signals + pizza_signals + gdelt_alerts[:5]
        
        # 6. Update Store
        self.news_store.update_osint_buffer(all_signals, threat_level)
        
        return self.news_store.get_osint_data()

    def _calculate_threat_score(self, keywords, pizza, gdelt) -> float:
        """
        Implements the scoring algorithm with time-decay (simplified for now).
        """
        score = 0
        # Keyword velocity (Base Points: 10)
        for kw in keywords:
            score += kw["score"] * 10
            
        # Pizza Index (Base Points: 20 per anomaly)
        for p in pizza:
            if "Unusual" in p["signal"]:
                score += 20
        
        # GDELT (Base Points: 10 per recent alert)
        score += len(gdelt) * 10
        
        return score

    def _map_score_to_level(self, score: float) -> str:
        if score <= 30: return "Green"
        if score <= 60: return "Yellow"
        if score <= 90: return "Red"
        return "Black"
