import pytest
from app.internal.news_store import NewsStore, OSINTSignal
from datetime import datetime, timezone, timedelta
import uuid

@pytest.mark.asyncio
async def test_osint_buffer_caching():
    store = NewsStore(api_token="test")
    test_signals: list[OSINTSignal] = [{
        "id": str(uuid.uuid4()),
        "source": "twitter",
        "signal_type": "keyword_spike",
        "region": "global",
        "keywords": ["blackout"],
        "velocity_pct": 320.0,
        "threat_points": 80,
        "raw_snippet": "Blackout reported in tehran",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
    }]
    store.update_osint_buffer(test_signals, threat_level="RED", threat_score=80)
    data = store.get_osint_data()
    assert data["threat_level"] == "RED"
    assert data["threat_score"] == 80
    assert data["signals"] == test_signals
    assert isinstance(data["last_updated"], datetime)

@pytest.mark.asyncio
async def test_osint_ttl_purging():
    store = NewsStore(api_token="test")
    now = datetime.now(timezone.utc)
    expired_at = (now - timedelta(hours=1)).isoformat()
    valid_at = (now + timedelta(hours=1)).isoformat()
    
    test_signals: list[OSINTSignal] = [
        {
            "id": "exp",
            "expires_at": expired_at,
            "source": "twitter",
            "threat_points": 10
        },
        {
            "id": "val",
            "expires_at": valid_at,
            "source": "gdelt",
            "threat_points": 20
        }
    ]
    
    store.update_osint_buffer(test_signals)
    removed = store.purge_expired_signals()
    assert removed == 1
    active = store.get_active_signals()
    assert len(active) == 1
    assert active[0]["id"] == "val"
