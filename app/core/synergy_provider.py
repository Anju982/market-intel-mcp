import asyncio
import logging
import os
from datetime import datetime, timedelta

import pandas as pd

from app.core import technical
from app.core import yfinance as yf_core
from app.core.finsense import analyze_headlines
from app.core.historical import get_historical_prices
from app.core.news import fetch_commodity_news_async, fetch_symbol_news_async
from app.core.nlp_service import NLPService

logger = logging.getLogger(__name__)

# The FinSense Space can take a minute to wake; news should not wait that long.
FINSENSE_TIMEOUT_SECONDS = 15

FH_TICKER_MAP = {"GC=F": "XAU", "SI=F": "XAG", "CL=F": "WTI", "BZ=F": "BRENT", "NG=F": "NATGAS"}


async def _finsense_score(headlines: list[str]) -> float | None:
    """Consensus from the FinSense Space, or None if it cannot answer in time."""
    try:
        verdict = await asyncio.wait_for(analyze_headlines(headlines), FINSENSE_TIMEOUT_SECONDS)
    except asyncio.TimeoutError:
        logger.warning("FinSense fallback timed out")
        return None
    return verdict["mean_sentiment_score"] if verdict.get("ok") else None


class SynergyDataProvider:
    def __init__(self):
        self.nlp = NLPService()
        self.cache = {}
        self.cache_ttl = timedelta(minutes=10)
        self.max_cache_size = 20
        self.api_key = os.getenv("FinHubAPI")

    async def _fetch_technical(self, symbol: str | None, now: datetime, loop: asyncio.AbstractEventLoop) -> dict:
        if not symbol:
            return {}
        hist_data = await loop.run_in_executor(None, get_historical_prices, symbol, now - timedelta(days=30), now)
        if not hist_data:
            return {}
        df = pd.DataFrame(hist_data)
        df = technical.calculate_indicators(df)
        # get_latest_indicators() returns lowercase keys (e.g. "sma_20") and
        # never includes "price" at all — latest.get("SMA_20")/.get("price")
        # were always None regardless of data availability. The raw price
        # comes straight from the dataframe, same as get_technical_analysis.
        latest = technical.get_latest_indicators(df)
        price = float(df["price"].iloc[-1]) if "price" in df.columns and not df.empty else None
        sma20 = latest.get("sma_20")
        return {
            "price": price,
            "sma20": sma20,
            "bullish": price is not None and sma20 is not None and price > sma20,
        }

    async def get_synergy_data(self, symbol: str | None = None, news_store=None) -> dict:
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
        articles = []

        try:
            if symbol:
                # Try to resolve to a Finnhub-friendly symbol if possible
                fh_symbol = FH_TICKER_MAP.get(symbol, symbol)

                if self.api_key:
                    logger.info(f"Fetching Finnhub news for {fh_symbol}...")
                    articles = await fetch_symbol_news_async(fh_symbol, self.api_key)

                if not articles:
                    logger.info(f"Falling back to yfinance news for {symbol}...")
                    articles = await loop.run_in_executor(None, yf_core.get_ticker_news, symbol)
            elif news_store:
                # For general news, use the injected news_store
                news_data = news_store.get_news_since()
                articles = news_data.get("items", [])

                if not articles:
                    # If empty, trigger an update on-demand
                    logger.info("NewsStore is empty, triggering on-demand update...")
                    await news_store.update_news()
                    news_data = news_store.get_news_since()
                    articles = news_data.get("items", [])
            else:
                if self.api_key:
                    logger.info("Fetching global commodity news from Finnhub...")
                    articles = await fetch_commodity_news_async(self.api_key)

                if not articles:
                    logger.info("Falling back to yfinance SPY news...")
                    articles = await loop.run_in_executor(None, yf_core.get_ticker_news, "SPY")
        except Exception as e:
            logger.error(f"Error fetching news in SynergyProvider: {e}")
            articles = []

        # Technical data is independent of whether any news was found, so it
        # must not be skipped just because the news fetch came up empty —
        # that previously made get_market_mood's technical block go null for
        # any symbol with no recent news, even when prices were available.
        if not articles:
            tech_data = await self._fetch_technical(symbol, now, loop)
            return {"articles": [], "consensus_score": None, "technical": tech_data}

        # Filter articles that actually have titles to avoid NLP errors
        def get_article_title(a):
            return a.get("title") or a.get("content", {}).get("title") or a.get("headline")

        valid_articles = [a for a in articles if get_article_title(a)]
        if not valid_articles:
            tech_data = await self._fetch_technical(symbol, now, loop)
            return {"articles": [], "consensus_score": None, "technical": tech_data}

        # 3. Enrich Top 3 News
        tasks = []
        labels = ["Energy", "Tech", "Finance", "Commodities", "Macroeconomics", "Geopolitics"]
        for a in valid_articles[:3]:
            tasks.append(self.nlp.get_sentiment(get_article_title(a)))
            tasks.append(self.nlp.categorize_news(get_article_title(a), labels))

        enrichment_results = await asyncio.gather(*tasks, return_exceptions=True)

        sentiments = enrichment_results[0::2]
        categories = enrichment_results[1::2]

        enriched_articles = []
        scalars = []
        sentiment_failures = 0
        for i, a in enumerate(valid_articles):
            title = get_article_title(a) or "No title"
            url = a.get("url") or a.get("link") or a.get("content", {}).get("canonicalUrl", {}).get("url") or "#"
            pub = (
                a.get("publisher")
                or a.get("source_name")
                or a.get("content", {}).get("provider", {}).get("displayName")
                or "Unknown"
            )

            item = {"title": title, "url": url, "publisher": pub, "enriched": False}

            s = sentiments[i] if i < len(sentiments) else None
            # NLPService reports a failed call as label "error". Counting that
            # as 0.0 would pass an outage off as neutral sentiment.
            failed = isinstance(s, Exception) or (isinstance(s, dict) and s.get("label") == "error")
            if failed:
                sentiment_failures += 1
            elif s is not None:
                c = categories[i]

                item["sentiment"] = s
                item["category"] = c if not isinstance(c, Exception) else "General"
                item["enriched"] = True

                # Calculate scalar for consensus
                val = 0.0
                if isinstance(s, dict):
                    if s.get("label") == "positive":
                        val = 1.0 * s.get("score", 0.0)
                    elif s.get("label") == "negative":
                        val = -1.0 * s.get("score", 0.0)
                scalars.append(val)

            enriched_articles.append(item)

        consensus_score = sum(scalars) / len(scalars) if scalars else None
        warning = None
        if sentiment_failures:
            warning = f"Sentiment scoring failed for {sentiment_failures} of {len(sentiments)} headlines."
        # Hugging Face scored nothing, so ask FinSense about the same headlines.
        if sentiment_failures and consensus_score is None:
            headlines = [get_article_title(a) for a in valid_articles[: len(sentiments)]]
            consensus_score = await _finsense_score(headlines)
            if consensus_score is not None:
                warning += " The consensus score comes from FinSense instead."

        # 4. Fetch Technicals (only if symbol provided)
        tech_data = await self._fetch_technical(symbol, now, loop)

        # 5. Final Package
        result = {
            "articles": enriched_articles,
            "consensus_score": consensus_score,
            "technical": tech_data,
            "timestamp": now,
        }
        if warning:
            result["warning"] = warning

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
