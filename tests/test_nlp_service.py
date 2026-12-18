from types import SimpleNamespace

import pytest

from app.core.nlp_service import NLPService


def test_nlp_service_init_no_token(monkeypatch):
    # Ensure token is NOT in environment
    monkeypatch.delenv("HUGGINGFACE_TOKEN", raising=False)
    with pytest.raises(ValueError, match="HUGGINGFACE_TOKEN not found"):
        NLPService(token=None)


def test_nlp_service_init_with_token():
    service = NLPService(token="fake_token")
    assert service.token == "fake_token"
    assert service.client is not None


@pytest.mark.asyncio
async def test_get_sentiment(mocker):
    # Mock AsyncInferenceClient.text_classification
    mock_tc = mocker.patch("huggingface_hub.AsyncInferenceClient.text_classification", new_callable=mocker.AsyncMock)
    mock_tc.return_value = [SimpleNamespace(label="positive", score=0.9)]

    service = NLPService(token="fake_token")
    result = await service.get_sentiment("Market is bullish")
    assert result["label"] == "positive"
    assert result["score"] == 0.9


@pytest.mark.asyncio
async def test_categorize_news(mocker):
    # Mock AsyncInferenceClient.zero_shot_classification
    mock_zsc = mocker.patch(
        "huggingface_hub.AsyncInferenceClient.zero_shot_classification", new_callable=mocker.AsyncMock
    )
    mock_zsc.return_value = [SimpleNamespace(label="Energy", score=0.8)]

    service = NLPService(token="fake_token")
    category = await service.categorize_news("Oil prices surge", ["Energy", "Tech"])
    assert category == "Energy"
