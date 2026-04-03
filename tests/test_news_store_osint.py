import pytest
from app.internal.NewsStore import NewsStore
from datetime import datetime, timezone

@pytest.mark.asyncio
async def test_osint_buffer_caching():
    store = NewsStore(api_token="test")
    test_signals = [{"type": "X_VELOCITY", "keyword": "blackout", "score": 40}]
    store.update_osint_buffer(test_signals, threat_level="Green")
    data = store.get_osint_data()
    assert data["threat_level"] == "Green"
    assert data["signals"] == test_signals
    assert isinstance(data["last_updated"], datetime)
