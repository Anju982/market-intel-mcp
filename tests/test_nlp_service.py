import pytest
import os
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
