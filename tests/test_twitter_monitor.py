import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.core.osint.twitter_monitor import TwitterMonitor
from datetime import datetime, timezone, timedelta

@pytest.mark.asyncio
async def test_get_keyword_velocity_detailed():
    monitor = TwitterMonitor(cookies='{"mock": "true"}')
    
    # Mock search_with_jitter instead of get_keyword_velocity
    with patch.object(monitor, 'search_with_jitter', new_callable=AsyncMock) as mock_search:
        now = datetime.now(timezone.utc)
        
        # Create mock tweets
        mock_tweet_recent = MagicMock()
        mock_tweet_recent.created_at = now - timedelta(minutes=10)
        mock_tweet_recent.text = "Recent news about blackout"
        
        mock_tweet_older = MagicMock()
        mock_tweet_older.created_at = now - timedelta(minutes=45)
        mock_tweet_older.text = "Older news about blackout"
        
        mock_search.return_value = [mock_tweet_recent, mock_tweet_older]
        
        result = await monitor.get_keyword_velocity_detailed("blackout")
        
        assert result["keyword"] == "blackout"
        assert result["recent_count"] == 1
        assert result["velocity_pct"] == 0.0 # (1-1)/1 * 100
        assert len(result["snippets"]) > 0

@pytest.mark.asyncio
async def test_scan_all_tiers():
    monitor = TwitterMonitor(cookies='{"mock": "true"}')
    
    # Mock get_keyword_velocity_detailed
    with patch.object(monitor, 'get_keyword_velocity_detailed', new_callable=AsyncMock) as mock_vel:
        mock_vel.return_value = {
            "keyword": "test",
            "recent_count": 5,
            "velocity_pct": 200.0,
            "snippets": ["test snippet"]
        }
        
        # Mock open to avoid real keywords.json if needed, but we can use real one if it exists
        signals = await monitor.scan_all_tiers()
        assert isinstance(signals, list)
        if signals:
            assert signals[0]["source"] == "twitter"
            assert signals[0]["velocity_pct"] == 200.0
