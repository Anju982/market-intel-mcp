"""Sentiment and sector tagging for headlines, using an Ollama decision model."""

import logging
from typing import Any

from app.core.ai_provider import AIClient, get_ai_client

logger = logging.getLogger(__name__)

SECTORS = {
    "Energy": "Oil, gas, power and energy companies",
    "Tech": "Technology companies and products",
    "Finance": "Banks, lenders, brokers and financial firms",
    "Commodities": "Metals, crops and other raw materials",
    "Macroeconomics": "Central banks, inflation, jobs and growth",
    "Geopolitics": "Conflict, diplomacy, sanctions and trade policy",
}

QUESTIONS = {
    "sentiment": {
        "type": "choice",
        "instructions": "What does this news imply for the price of the asset or company it is about?",
        "criteria": {
            "positive": "Good news, likely to push the price up",
            "negative": "Bad news, likely to push the price down",
            "neutral": "Routine or factual, with no clear effect on the price",
        },
    },
    "sector": {
        "type": "choice",
        "instructions": "Which sector does this news mainly belong to?",
        "criteria": SECTORS,
    },
}


class NLPService:
    def __init__(self, ai_client: AIClient | None = None):
        self.ai_client = ai_client or get_ai_client()
        if not self.ai_client.is_configured("ollama"):
            raise ValueError(f"News sentiment is unavailable: {self.ai_client.missing_key_message('ollama')}")

    async def analyze(self, text: str) -> tuple[dict[str, Any], str]:
        """Return (sentiment, sector) for one piece of news, from a single model call.

        A failed call gives the sentiment label "error" rather than raising, so
        callers can tell an outage from neutral news.
        """
        if not text or not text.strip():
            return {"label": "neutral", "score": 0.0}, "General"
        try:
            answers = await self.ai_client.decide(text, QUESTIONS)
            sentiment = answers["sentiment"]
            label = sentiment["choice"]
            return {"label": label, "score": sentiment["probabilities"][label]}, answers["sector"]["choice"]
        except Exception as e:
            logger.error(f"Sentiment analysis failed: {e!r}")
            return {"label": "error", "score": 0.0, "error": str(e)}, "General"
