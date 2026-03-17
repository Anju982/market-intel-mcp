import asyncio
import os
from app.core.intelligence import get_intelligence_engine
from unittest.mock import MagicMock, AsyncMock
from types import SimpleNamespace

async def test_integration():
    print("Testing MarketIntelligence + NLPService Integration...")
    
    # Mock environment
    os.environ["GEMINI_API_KEY"] = "fake_gemini"
    os.environ["HUGGINGFACE_TOKEN"] = "fake_hf"
    
    # Get engine
    engine = get_intelligence_engine()
    
    # Mock NLP service methods to avoid real API calls
    engine.nlp.get_sentiment = AsyncMock(return_value={"label": "positive", "score": 0.95})
    engine.nlp.categorize_news = AsyncMock(return_value="Energy")
    
    # Mock search signals
    engine.get_search_signals = AsyncMock(return_value=[
        {"title": "Oil surges", "body": "Oil prices are up 5% today due to supply concerns."},
        {"title": "Tech stocks fall", "body": "NASDAQ dropped as interest rates rose."}
    ])
    
    # Mock Gemini client
    engine.client = MagicMock()
    engine.client.models.generate_content = MagicMock(return_value=SimpleNamespace(text="Synthesized Report"))
    
    # Run synthesis
    result = await engine.synthesize_market_view("GOLD", "Commodities", {"price": 2000})
    
    print(f"Result: {result}")
    assert result == "Synthesized Report"
    assert engine.nlp.get_sentiment.called
    assert engine.nlp.categorize_news.called
    print("Integration test passed!")

if __name__ == "__main__":
    asyncio.run(test_integration())
