import asyncio
import json
import logging
import os
from datetime import datetime, timedelta, timezone

from app.core.osint.global_monitor import GlobalMonitor
from app.core.osint.twitter_monitor import TwitterMonitor
from app.internal.news_store import NewsStore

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
            with open(path) as f:
                return json.load(f)
        return default

    async def get_latest_monitor_data(self, force_refresh: bool = False) -> dict:
        """
        Returns monitor data from cache if fresh, otherwise triggers a refresh.
        """
        cached_data = self.news_store.get_osint_data()
        last_updated = cached_data.get("last_updated")

        is_fresh = last_updated and (
            datetime.now(timezone.utc) - last_updated < timedelta(minutes=self.cache_ttl_minutes)
        )
        if not force_refresh and is_fresh:
            logger.info("MonitorManager: Returning fresh cached data.")
            return cached_data

        return await self.refresh_monitor_data()

    async def refresh_monitor_data(self) -> dict:
        """
        Triggers a full refresh across all OSINT monitors.
        """
        logger.info("MonitorManager: Starting full OSINT refresh...")

        self.twitter.searches = self.twitter.failed_searches = 0
        self.global_mon.status = {}

        # 1. Fetch Twitter signals (Tiers + Pizza Index)
        twitter_signals_task = self.twitter.scan_all_tiers()
        pizza_signals_task = self.twitter.get_pizza_index_signals()

        # 2. Fetch Conflict signals (GDELT + ACLED)
        gdelt_signals_task = self.global_mon.fetch_gdelt_signals()
        acled_me_task = self.global_mon.fetch_acled_signals("Middle East")
        acled_sa_task = self.global_mon.fetch_acled_signals("South Asia")

        all_new_signals_lists = await asyncio.gather(
            twitter_signals_task, pizza_signals_task, gdelt_signals_task, acled_me_task, acled_sa_task
        )

        new_signals = []
        for sig_list in all_new_signals_lists:
            new_signals.extend(sig_list)

        # 3. Calculate Threat Score & Level
        sources = {"twitter": self.twitter.status, **self.global_mon.status}
        if "ok" in sources.values():
            threat_score = self._calculate_composite_threat_score(new_signals)
            threat_level = self._map_score_to_level(threat_score)
        else:
            # Nothing answered, so no signals says nothing about the threat.
            threat_score, threat_level = None, "Unknown"

        # 4. Update Store
        self.news_store.update_osint_buffer(new_signals, threat_level, threat_score, sources)

        return self.news_store.get_osint_data()

    def _calculate_composite_threat_score(self, signals: list[dict]) -> int:
        """
        Aggregate OSINT signals into a single composite threat score (0–100).
        Weighting: acled > twitter tier1 > gdelt > pizza_index > twitter tier2
        """
        if not signals:
            return 0

        source_weights = {"twitter": 1.0, "acled": 1.2, "gdelt": 0.8, "maps": 0.7, "marine": 0.6}
        weighted_scores = []

        for s in signals:
            w = source_weights.get(s["source"], 1.0)
            weighted_scores.append(s.get("threat_points", 0) * w)

        # Take average of top 5 signals to determine composite threat
        sorted_scores = sorted(weighted_scores, reverse=True)
        top_scores = sorted_scores[:5]
        if not top_scores:
            return 0

        composite = min(100, int(sum(top_scores) / len(top_scores)))
        return composite

    def _map_score_to_level(self, score: int) -> str:
        if score <= 39:
            return "Green"
        if score <= 64:
            return "Yellow"
        if score <= 84:
            return "Red"
        return "Black"
