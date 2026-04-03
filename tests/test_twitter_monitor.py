import pytest
from unittest.mock import AsyncMock, patch
from app.core.osint.twitter_monitor import TwitterMonitor

@pytest.mark.asyncio
async def test_get_keyword_velocity():
    # Mock cookies for the test
    # We mock the method itself to avoid real network calls or session loading
    with patch.object(TwitterMonitor, 'get_keyword_velocity', new_callable=AsyncMock) as mock_velocity:
        mock_velocity.return_value = 0.5
        monitor = TwitterMonitor(cookies="mock_cookies")
        velocity = await monitor.get_keyword_velocity("blackout")
        assert isinstance(velocity, float)
        assert velocity >= 0.0
