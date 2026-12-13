import aiohttp
import os
import logging
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)

class NLPService:
    def __init__(self, token: Optional[str] = None):
        self.token = token or os.getenv("HUGGINGFACE_TOKEN")
        if not self.token:
            raise ValueError("HUGGINGFACE_TOKEN not found in environment or arguments")

        # Use aiohttp ClientSession for connection pooling
        # wait, huggingface_hub.AsyncInferenceClient manages its own aiohttp session.
