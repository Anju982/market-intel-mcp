"""Liveness and configuration introspection."""

from fastapi import APIRouter

from app.config.config import SYMBOL_MAP
from app.core.ai_provider import get_ai_client

router = APIRouter(tags=["health"])


@router.get("/health")
async def health():
    ai_client = get_ai_client()
    return {
        "status": "ok",
        "tracked_symbols": len(SYMBOL_MAP),
        "ws_enabled": True,
        "ai_provider": ai_client.provider,
        "ai_model": ai_client.active_model,
        "mcp_enabled": True,
    }
