import os
import logging
import asyncio
from typing import List, Dict, Optional
from duckduckgo_search import DDGS
from google import genai
from google.genai import types
from datetime import datetime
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

class MarketIntelligence:
    def __init__(self, gemini_api_key: str, finhub_api_key: str = None):
        self.api_key = gemini_api_key
        self.finhub_api_key = finhub_api_key
        if self.api_key:
            self.client = genai.Client(api_key=self.api_key)
            self.model_id = 'gemini-2.5-flash' 
        else:
            self.client = None
            logger.warning("Gemini API key not found. Intelligence features will be limited.")
            
        try:
            self.nlp = NLPService()
        except Exception as e:
            logger.warning(f"NLP Service failed to initialize: {e}")
            self.nlp = None

    async def get_search_signals(self, query: str, max_results: int = 5) -> List[Dict]:
        """Fetch raw search signals from DuckDuckGo."""
        try:
            import asyncio
            def _search():
                with DDGS() as ddgs:
                    return list(ddgs.text(query, max_results=max_results))
            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(None, _search)
        except Exception as e:
            logger.error(f"DuckDuckGo search error: {e}")
            return []

    async def search_news_finhub(self, symbol: str) -> List[Dict]:
        """Fetch news from Finnhub for a symbol."""
        if not self.finhub_api_key:
            return []
        from app.core.news import fetch_symbol_news_async
        return await fetch_symbol_news_async(symbol, self.finhub_api_key)

    async def search_news_ddg(self, symbol: str, category: str) -> List[Dict]:
        """Fetch news from DuckDuckGo for a symbol."""
        query = f"{symbol} {category} market news latest"
        signals = await self.get_search_signals(query, max_results=10)
        return signals

    async def search_agent(self, symbol: str, category: str, tech_ticker: str = None) -> Dict:
        """
        Web Search Agent: Aggregates news from Finnhub and DuckDuckGo.
        """
        ticker = tech_ticker or symbol
        
        # Format ticker for Finnhub
        fh_ticker = ticker
        if ":" in ticker:
            fh_ticker = ticker.split(":")[-1].replace("_", "")
            
        fh_news_task = asyncio.create_task(self.search_news_finhub(fh_ticker))
        ddg_news_task = asyncio.create_task(self.search_news_ddg(symbol, category))
        
        fh_news, ddg_news = await asyncio.gather(fh_news_task, ddg_news_task)
        
        return {
            "symbol": symbol,
            "finnhub": fh_news,
            "duckduckgo": ddg_news
        }

    async def synthesize_market_view(self, symbol: str, category: str, current_metrics: Dict, historical_data: Optional[List] = None) -> str:
        """Synthesize market intelligence using Gemini."""
        if not self.client:
            return "Intelligence synthesis unavailable: GEMINI_API_KEY is not configured in the environment."

        # 1. Get raw signals
        search_query = f"{symbol} {category} market news technical analysis geopolitical risk {datetime.now().strftime('%Y-%m-%d')}"
        signals = await self.get_search_signals(search_query)
        
        signal_text_parts = []
        if self.nlp:
            # Enrich top 3 signals with HF NLP
            # ⚡ Bolt Optimization: Grouping all NLP sentiment and categorization tasks into a single list
            # to be executed concurrently via asyncio.gather(), reducing I/O bottleneck latency
            # compared to awaiting each pair sequentially in the loop.
            nlp_tasks = []
            for s in signals[:3]:
                sentiment_task = self.nlp.get_sentiment(s['body'])
                category_task = self.nlp.categorize_news(s['title'], ["Energy", "Tech", "Finance", "Commodities", "Macroeconomics"])
                nlp_tasks.extend([sentiment_task, category_task])
                
            results = await asyncio.gather(*nlp_tasks) if nlp_tasks else []

            for i, s in enumerate(signals[:3]):
            nlp_tasks = []
            for s in signals[:3]:
                nlp_tasks.append(self.nlp.get_sentiment(s['body']))
                nlp_tasks.append(self.nlp.categorize_news(s['title'], ["Energy", "Tech", "Finance", "Commodities", "Macroeconomics"]))

            # Execute all tasks concurrently
            results = await asyncio.gather(*nlp_tasks)

            for i, s in enumerate(signals[:3]):
                sentiment = results[i * 2]
                sector = results[i * 2 + 1]
        if self.nlp and signals:
            # Enrich top 3 signals with HF NLP concurrently
            tasks = []
            top_signals = signals[:3]
            for s in top_signals:
                tasks.append(self.nlp.get_sentiment(s['body']))
                tasks.append(self.nlp.categorize_news(s['title'], ["Energy", "Tech", "Finance", "Commodities", "Macroeconomics"]))

            results = await asyncio.gather(*tasks)

            for i, s in enumerate(top_signals):
                sentiment = results[i*2]
                sector = results[i*2 + 1]
                signal_text_parts.append(
                    f"- [{sector}] {s['title']} (Sentiment: {sentiment['label']}, Score: {sentiment['score']:.2f})"
                )
        if self.nlp:
            # Enrich top 3 signals with HF NLP concurrently to improve performance
            nlp_tasks = []
            for s in signals[:3]:
                nlp_tasks.append(self.nlp.get_sentiment(s['body']))
                nlp_tasks.append(self.nlp.categorize_news(s['title'], ["Energy", "Tech", "Finance", "Commodities", "Macroeconomics"]))

            if nlp_tasks:
                nlp_results = await asyncio.gather(*nlp_tasks)
                
                for i, s in enumerate(signals[:3]):
                    sentiment = nlp_results[i*2]
                    sector = nlp_results[i*2 + 1]
                    signal_text_parts.append(
                        f"- [{sector}] {s['title']} (Sentiment: {sentiment['label']}, Score: {sentiment['score']:.2f})"
                    )
            
            # Add remaining signals without enrichment to save tokens/time
            for s in signals[3:]:
                signal_text_parts.append(f"- {s['title']}: {s['body'][:200]}...")
        else:
            signal_text_parts = [f"- {s['title']}: {s['body']}" for s in signals]
            
        signal_text = "\n".join(signal_text_parts)

        # 2. Prepare context
        context = f"""
        SYMBOL: {symbol}
        CATEGORY: {category}
        CURRENT METRICS: {current_metrics}
        HISTORICAL SNAPSHOT: {historical_data[:10] if historical_data else 'N/A'}
        
        RAW SEARCH SIGNALS:
        {signal_text}
        """

        # 3. Generate Analysis
        try:
            response = await asyncio.to_thread(
                self.client.models.generate_content,
                model=self.model_id,
                contents=f"{ANALYST_PROMPT}\n\nUSER DATA:\n{context}"
            )
            return response.text
        except Exception as e:
            logger.error(f"Gemini generation error: {e}")
            return f"Error synthesizing intelligence: {str(e)}"

    async def chat_with_analyst(self, symbol: str, query: str, context_data: Dict) -> str:
        """Interactive chat with the market analyst persona."""
        if not self.client:
            return "Chat unavailable: GEMINI_API_KEY is not configured in the environment."

        chat_prompt = f"""
        {ANALYST_PROMPT}

        You are currently engaged in a direct chat with a user about the symbol {symbol}.
        
        CONTEXT DATA:
        {context_data}

        USER QUERY:
        {query}

        Respond directly to the user's query in your analyst persona. Be concise, authoritative, and helpful.
        If the user asks a specific question about the asset, use the context data provided.
        """

        try:
            response = await asyncio.to_thread(
                self.client.models.generate_content,
                model=self.model_id,
                contents=chat_prompt
            )
            return response.text
        except Exception as e:
            logger.error(f"Gemini chat error: {e}")
            return f"Error during chat: {str(e)}"

    async def synthesize_geopolitical_threat(self, osint_data: Dict) -> str:
        """Synthesize geopolitical threat analysis from OSINT signals."""
        if not self.client:
            return "Threat synthesis unavailable: GEMINI_API_KEY missing."

        threat_level = osint_data.get("threat_level", "Unknown")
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
        {ANALYST_PROMPT}
        
        TASK: Synthesize a Geopolitical Threat Assessment based on unconventional OSINT signals.
        
        CURRENT OSINT DATA:
        Composite Threat Level: {threat_level}
        Composite Threat Score: {threat_score}/100
        
        Active Signals:
        {signal_text}
        
        Synthesize these signals into a Situational Awareness report. Weight ACLED fatalities and Twitter Tier 1 spikes highest. Identify potential 'lead time' advantages for Sri Lanka (SL) and UAE markets.
        """

        try:
            response = await asyncio.to_thread(
                self.client.models.generate_content,
                model=self.model_id,
                contents=prompt
            )
            return response.text
        except Exception as e:
            logger.error(f"Geopolitical synthesis error: {e}")
            return "Error synthesizing threat level analysis."

# Singleton instance
intelligence_engine: Optional[MarketIntelligence] = None

def get_intelligence_engine() -> MarketIntelligence:
    global intelligence_engine
    if intelligence_engine is None:
        api_key = os.getenv("GEMINI_API_KEY")
        fh_key = os.getenv("FinHubAPI")
        intelligence_engine = MarketIntelligence(api_key, fh_key)
    return intelligence_engine
