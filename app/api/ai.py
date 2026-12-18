"""AI provider selection and model discovery routes."""

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core.ai_provider import get_ai_client

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/ai", tags=["ai"])


class AIProviderRequest(BaseModel):
    provider: str
    model: Optional[str] = None
    vision_model: Optional[str] = None


@router.get("/provider")
async def get_ai_provider_status():
    """Return the active AI provider and model configuration."""
    return get_ai_client().get_status()


@router.post("/provider")
async def set_ai_provider(request: AIProviderRequest):
    """Select the active AI provider ('ollama' or 'gemini') with optional model overrides."""
    try:
        return get_ai_client().select_provider(
            provider=request.provider,
            model=request.model,
            vision_model=request.vision_model,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("/models")
async def list_ai_models():
    """List available Ollama Cloud models from https://ollama.com/api/tags."""
    ai_client = get_ai_client()
    try:
        models = await ai_client.list_ollama_models()
    except Exception as e:
        raise HTTPException(
            status_code=502, detail=f"Failed to fetch Ollama Cloud models: {str(e)}"
        ) from e
    return {
        "provider": ai_client.provider,
        "models": [m.get("name") for m in models if m.get("name")],
        "raw": models,
    }
