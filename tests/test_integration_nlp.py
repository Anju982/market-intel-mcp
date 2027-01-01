import asyncio
import os
from unittest.mock import AsyncMock

from app.core.ai_provider import reset_ai_client
from app.core.intelligence import MarketIntelligence


async def test_integration():
    print("Testing MarketIntelligence + NLPService + AIClient Integration...")

    os.environ["AI_PROVIDER"] = "ollama"
    os.environ["OLLAMA_API_KEY"] = "fake_ollama"
    reset_ai_client()

    engine = MarketIntelligence()

    # Mock NLP service methods to avoid real API calls
    engine.nlp.analyze = AsyncMock(return_value=({"label": "positive", "score": 0.95}, "Energy"))

    # Mock search signals
    engine.get_search_signals = AsyncMock(
        return_value=[
            {"title": "Oil surges", "body": "Oil prices are up 5% today due to supply concerns."},
            {"title": "Tech stocks fall", "body": "NASDAQ dropped as interest rates rose."},
        ]
    )

    # Mock unified AI client
    engine.ai_client.generate_text = AsyncMock(return_value="Synthesized Report")

    result = await engine.synthesize_market_view("GOLD", "Commodities", {"price": 2000})

    print(f"Result: {result}")
    assert result == "Synthesized Report"
    assert engine.nlp.analyze.called
    prompt = engine.ai_client.generate_text.call_args.kwargs["prompt"]
    assert "[Energy] Oil surges (Sentiment: positive, Score: 0.95)" in prompt
    assert engine.ai_client.generate_text.called
    print("Integration test passed!")


if __name__ == "__main__":
    asyncio.run(test_integration())
