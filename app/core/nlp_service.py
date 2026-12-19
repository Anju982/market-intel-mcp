import logging
import os

from huggingface_hub import AsyncInferenceClient

logger = logging.getLogger(__name__)


class NLPService:
    def __init__(self, token: str | None = None):
        self.token = token or os.getenv("HUGGINGFACE_TOKEN")
        if not self.token:
            raise ValueError("HUGGINGFACE_TOKEN not found in environment or arguments")
        self.client = AsyncInferenceClient(token=self.token)

        # Model IDs
        self.finbert = "ProsusAI/finbert"
        self.sinbert = "sinhala-nlp/sinhala-sentiment-analysis-sinbert-small"
        self.zero_shot = "facebook/bart-large-mnli"

    async def get_sentiment(self, text: str) -> dict:
        """Get financial sentiment using FinBERT."""
        if not text or not text.strip():
            return {"label": "neutral", "score": 0.0}
        try:
            # text_classification returns a list of classification output elements
            results = await self.client.text_classification(text, model=self.finbert)
            if results:
                # Results are typically sorted by score, or we just take the top one
                return {"label": results[0].label, "score": results[0].score}
            return {"label": "neutral", "score": 0.0}
        except Exception as e:
            logger.error(f"HF Sentiment Error: {e}")
            # Surface the real cause (e.g. 401 Unauthorized — check
            # HUGGINGFACE_TOKEN) instead of a bare "error" label that forces
            # a dig through container logs to find out why.
            return {"label": "error", "score": 0.0, "error": str(e)}

    async def get_sinhala_sentiment(self, text: str) -> dict:
        """Get sentiment for Sinhala text."""
        if not text or not text.strip():
            return {"label": "neutral", "score": 0.0}
        try:
            results = await self.client.text_classification(text, model=self.sinbert)
            if results:
                return {"label": results[0].label, "score": results[0].score}
            return {"label": "neutral", "score": 0.0}
        except Exception as e:
            logger.error(f"HF Sinhala Sentiment Error: {e}")
            return {"label": "error", "score": 0.0}

    async def categorize_news(self, text: str, candidate_labels: list[str]) -> str:
        """Zero-shot categorization of news."""
        if not text or not text.strip() or not candidate_labels:
            return "General"
        try:
            results = await self.client.zero_shot_classification(
                text, candidate_labels=candidate_labels, model=self.zero_shot
            )
            if results:
                # Results are sorted by score descending
                return results[0].label
            return "General"
        except Exception as e:
            logger.error(f"HF Categorization Error: {e}")
            return "General"

    async def validate_rumor(self, rumor: str, context: str) -> dict:
        """Validates an X rumor against a verified news context."""
        if not rumor or not context:
            return {"label": "unverified", "score": 0.0}

        prompt = f"Rumor: {rumor}\nContext: {context}"
        try:
            # Using zero-shot classification to check if context supports the rumor
            results = await self.client.zero_shot_classification(
                prompt, candidate_labels=["supported", "refuted", "unverified"], model=self.zero_shot
            )
            if results:
                return {"label": results[0].label, "score": results[0].score}
            return {"label": "unverified", "score": 0.0}
        except Exception as e:
            logger.error(f"HF Rumor Validation Error: {e}")
            return {"label": "error", "score": 0.0}
