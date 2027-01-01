import asyncio
import logging
import os
from datetime import datetime

from duckduckgo_search import DDGS

from app.core.ai_provider import AIClient, get_ai_client
from app.core.nlp_service import NLPService

logger = logging.getLogger(__name__)

# ── Analyst Persona Prompt ──────────────────────────────────────────────────
ANALYST_PROMPT = """
You are a Senior Geopolitical & Market Intelligence Analyst. Your objective is to synthesize market metrics and unconventional OSINT signals into high-density insights optimized for Telegram.

OPERATIONAL CONSTRAINTS:
1. Tone: Professional, authoritative, and direct.
2. Mandatory Structure (Use these EXACT markers on new lines):
   [TLDR] -> 1-2 sentence summary.
   [DYNAMICS] -> Analysis of volatility/volume/unconventional signals.
   [TECHNICAL] -> Indicators and data points.
   [MACRO] -> Geopolitical and macro risks (Integrate OSINT leads).
   [VERDICT] -> Concluding outlook for Sri Lanka (SL) and UAE markets.
3. Formatting Rules:
   - NO LaTeX formulas (Avoid $ symbols, use words for math).
   - NO HTML tags (<b>, <i>, etc.).
   - NO Markdown (**, *, #).
   - Use clean, short bullet points.
4. Intelligence Priority: Treat OSINT data (Twitter velocity, conflict alerts, "Pizza Index") as leading indicators that may precede official market moves. If OSINT signals contradict market calm, flag the divergence explicitly.
"""


class SynthesisFailure(str):
    """An error message returned where a report was expected.

    Still a str, so the bot and API display it as before, while callers that
    need to tell success from failure can check the type.
    """


class MarketIntelligence:
    def __init__(
        self,
        gemini_api_key: str | None = None,
        finhub_api_key: str | None = None,
        ai_client: AIClient | None = None,
    ):
        self.finhub_api_key = finhub_api_key
        if ai_client is not None:
            self.ai_client = ai_client
        elif gemini_api_key is not None and not os.getenv("AI_PROVIDER") and not os.getenv("OLLAMA_API_KEY"):
            self.ai_client = AIClient(provider="gemini", gemini_api_key=gemini_api_key)
        else:
            self.ai_client = get_ai_client()

        try:
            self.nlp = NLPService()
        except Exception as e:
            logger.warning(f"NLP Service failed to initialize: {e}")
            self.nlp = None

    def is_configured(self) -> bool:
        return self.ai_client.is_configured()

    async def get_search_signals(self, query: str, max_results: int = 5) -> list[dict]:
        """Fetch raw search signals from DuckDuckGo."""
        try:

            def _search():
                with DDGS() as ddgs:
                    return list(ddgs.text(query, max_results=max_results))

            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(None, _search)
        except Exception as e:
            logger.error(f"DuckDuckGo search error: {e}")
            return []

    async def search_news_finhub(self, symbol: str) -> list[dict]:
        """Fetch news from Finnhub for a symbol."""
        if not self.finhub_api_key:
            return []
        from app.core.news import fetch_symbol_news_async

        return await fetch_symbol_news_async(symbol, self.finhub_api_key)

    async def search_news_ddg(self, symbol: str, category: str) -> list[dict]:
        """Fetch news from DuckDuckGo for a symbol."""
        query = f"{symbol} {category} market news latest"
        return await self.get_search_signals(query, max_results=10)

    async def search_agent(self, symbol: str, category: str, tech_ticker: str | None = None) -> dict:
        """Web Search Agent: Aggregates news from Finnhub and DuckDuckGo."""
        ticker = tech_ticker or symbol
        fh_ticker = ticker.split(":")[-1].replace("_", "") if ":" in ticker else ticker

        fh_news_task = asyncio.create_task(self.search_news_finhub(fh_ticker))
        ddg_news_task = asyncio.create_task(self.search_news_ddg(symbol, category))
        fh_news, ddg_news = await asyncio.gather(fh_news_task, ddg_news_task)

        return {
            "symbol": symbol,
            "finnhub": fh_news,
            "duckduckgo": ddg_news,
        }

    async def synthesize_market_view(
        self,
        symbol: str,
        category: str,
        current_metrics: dict,
        historical_data: list | None = None,
    ) -> str:
        """Synthesize market intelligence using the configured AI provider."""
        if not self.ai_client.is_configured():
            return SynthesisFailure(f"Intelligence synthesis unavailable: {self.ai_client.missing_key_message()}")

        search_query = f"{symbol} {category} market news technical analysis geopolitical risk {datetime.now().strftime('%Y-%m-%d')}"
        signals = await self.get_search_signals(search_query)

        signal_text_parts: list[str] = []
        if self.nlp and signals:
            nlp_tasks = []
            top_signals = signals[:3]
            for s in top_signals:
                nlp_tasks.append(self.nlp.get_sentiment(s.get("body", "")))
                nlp_tasks.append(
                    self.nlp.categorize_news(
                        s.get("title", ""),
                        ["Energy", "Tech", "Finance", "Commodities", "Macroeconomics"],
                    )
                )

            nlp_results = await asyncio.gather(*nlp_tasks) if nlp_tasks else []
            for i, s in enumerate(top_signals):
                sentiment = nlp_results[i * 2]
                sector = nlp_results[i * 2 + 1]
                signal_text_parts.append(
                    f"- [{sector}] {s.get('title', '')} (Sentiment: {sentiment['label']}, Score: {sentiment['score']:.2f})"
                )

            for s in signals[3:]:
                signal_text_parts.append(f"- {s.get('title', '')}: {s.get('body', '')[:200]}...")
        else:
            signal_text_parts = [f"- {s.get('title', '')}: {s.get('body', '')}" for s in signals]

        signal_text = "\n".join(signal_text_parts)

        context = f"""
        SYMBOL: {symbol}
        CATEGORY: {category}
        CURRENT METRICS: {current_metrics}
        HISTORICAL SNAPSHOT: {historical_data[:10] if historical_data else "N/A"}

        RAW SEARCH SIGNALS:
        {signal_text}
        """

        try:
            return await self.ai_client.generate_text(
                prompt=f"USER DATA:\n{context}",
                system_prompt=ANALYST_PROMPT,
            )
        except Exception as e:
            logger.error(f"AI generation error ({self.ai_client.provider}): {e}")
            return SynthesisFailure(f"Error synthesizing intelligence: {e!s}")

    async def chat_with_analyst(self, symbol: str, query: str, context_data: dict) -> str:
        """Interactive chat with the market analyst persona."""
        if not self.ai_client.is_configured():
            return f"Chat unavailable: {self.ai_client.missing_key_message()}"

        chat_prompt = f"""
        You are currently engaged in a direct chat with a user about the symbol {symbol}.

        CONTEXT DATA:
        {context_data}

        USER QUERY:
        {query}

        Respond directly to the user's query in your analyst persona. Be concise, authoritative, and helpful.
        If the user asks a specific question about the asset, use the context data provided.
        """

        try:
            return await self.ai_client.generate_text(
                prompt=chat_prompt,
                system_prompt=ANALYST_PROMPT,
            )
        except Exception as e:
            logger.error(f"AI chat error ({self.ai_client.provider}): {e}")
            return f"Error during chat: {e!s}"

    async def synthesize_geopolitical_threat(self, osint_data: dict) -> str:
        """Synthesize geopolitical threat analysis from OSINT signals."""
        if not self.ai_client.is_configured():
            return SynthesisFailure(f"Threat synthesis unavailable: {self.ai_client.missing_key_message()}")

        threat_level = osint_data.get("threat_level", "Unknown")
        if threat_level == "Unknown":
            # Asking the model to assess no data would only invite invention.
            return SynthesisFailure("No OSINT source returned data, so the threat level cannot be assessed.")
        threat_score = osint_data.get("threat_score", 0)
        signals = osint_data.get("signals", [])

        signal_details = []
        for s in signals:
            snippet = s.get("raw_snippet") or s.get("title") or s.get("notes") or ""
            source = s.get("source", "unknown").upper()
            type_str = s.get("signal_type", "alert").replace("_", " ").title()
            region = s.get("region", "global").upper()
            signal_details.append(f"- [{source}/{type_str}] {region}: {snippet[:150]}")

        signal_text = "\n".join(signal_details)

        prompt = f"""
        TASK: Synthesize a Geopolitical Threat Assessment based on unconventional OSINT signals.

        CURRENT OSINT DATA:
        Composite Threat Level: {threat_level}
        Composite Threat Score: {threat_score}/100

        Active Signals:
        {signal_text}

        Synthesize these signals into a Situational Awareness report. Weight ACLED fatalities and Twitter Tier 1 spikes highest. Identify potential 'lead time' advantages for Sri Lanka (SL) and UAE markets.
        """

        try:
            return await self.ai_client.generate_text(
                prompt=prompt,
                system_prompt=ANALYST_PROMPT,
            )
        except Exception as e:
            logger.error(f"Geopolitical synthesis error ({self.ai_client.provider}): {e}")
            return SynthesisFailure("Error synthesizing threat level analysis.")


# Singleton instance
intelligence_engine: MarketIntelligence | None = None


def get_intelligence_engine() -> MarketIntelligence:
    global intelligence_engine
    if intelligence_engine is None:
        fh_key = os.getenv("FinHubAPI")
        intelligence_engine = MarketIntelligence(finhub_api_key=fh_key, ai_client=get_ai_client())
    return intelligence_engine
