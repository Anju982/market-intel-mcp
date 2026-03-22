import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import pandas as pd

from app.core.nlp_service import NLPService
from app.core.historical import get_historical_prices
from app.core import technical
from app.core import yfinance as yf_core

logger = logging.getLogger(__name__)

class SynergyDataProvider:
    def __init__(self):
        self.nlp = NLPService()
        self.cache = {}
        self.cache_ttl = timedelta(minutes=10)
        self.max_cache_size = 20

    async def get_synergy_data(self, symbol: Optional[str] = None) -> Dict:
        """
        Fetches enriched news and technical indicators for a symbol.
        If symbol is None, fetches general market news.
        """
        cache_key = symbol or "GENERAL_MARKET"
        now = datetime.now()

        # 1. Check Cache
        if cache_key in self.cache:
            ts, data = self.cache[cache_key]
            if now - ts < self.cache_ttl:
                return data

        # 2. Fetch Raw News
        loop = asyncio.get_running_loop()
        if symbol:
            articles = await loop.run_in_executor(None, yf_core.get_ticker_news, symbol)
        else:
            # For general news, we use the news_store (injected via bot_data or similar)
            # For simplicity in this provider, we'll fetch a broad market indicator news
            articles = await loop.run_in_executor(None, yf_core.get_ticker_news, "SPY")

        if not articles:
            return {"articles": [], "consensus_score": 0.0, "technical": {}}

        # 3. Enrich Top 3 News
        tasks = []
        labels = ["Energy", "Tech", "Finance", "Commodities", "Macroeconomics", "Geopolitics"]
        for a in articles[:3]:
            tasks.append(self.nlp.get_sentiment(a.get("title", "")))
            tasks.append(self.nlp.categorize_news(a.get("title", ""), labels))
        
        enrichment_results = await asyncio.gather(*tasks, return_exceptions=True)
        
        sentiments = enrichment_results[0::2]
        categories = enrichment_results[1::2]
        
        enriched_articles = []
        scalars = []
        for i, a in enumerate(articles):
            item = {
                "title": a.get("title", "No title"),
                "url": a.get("link", "#"),
                "publisher": a.get("publisher", "Unknown"),
                "enriched": False
            }
            
            if i < 3 and not isinstance(sentiments[i], Exception):
                s = sentiments[i]
                c = categories[i]
                
                item["sentiment"] = s
                item["category"] = c if not isinstance(c, Exception) else "General"
                item["enriched"] = True
                
                # Calculate scalar for consensus
                val = 0.0
                if s.get("label") == 'positive': val = 1.0 * s.get("score", 0.0)
                elif s.get("label") == 'negative': val = -1.0 * s.get("score", 0.0)
                scalars.append(val)
                
            enriched_articles.append(item)

        consensus_score = sum(scalars) / len(scalars) if scalars else 0.0

        # 4. Fetch Technicals (only if symbol provided)
        tech_data = {}
        if symbol:
            hist_data = await loop.run_in_executor(None, get_historical_prices, symbol, now - timedelta(days=30), now)
            if hist_data:
                df = pd.DataFrame(hist_data)
                df = technical.calculate_indicators(df)
                latest = technical.get_latest_indicators(df)
                tech_data = {
                    "price": latest.get("price"),
                    "sma20": latest.get("SMA_20"),
                    "bullish": latest.get("price", 0) > latest.get("SMA_20", 0) if latest.get("SMA_20") else False
                }

        # 5. Final Package
        result = {
            "articles": enriched_articles,
            "consensus_score": consensus_score,
            "technical": tech_data,
            "timestamp": now
        }

        # 6. Update Cache
        if len(self.cache) >= self.max_cache_size:
            oldest_key = min(self.cache.keys(), key=lambda k: self.cache[k][0])
            del self.cache[oldest_key]
        
        self.cache[cache_key] = (now, result)
        return result

# Singleton
_provider = None
def get_synergy_provider():
    global _provider
    if _provider is None:
        _provider = SynergyDataProvider()
    return _provider
