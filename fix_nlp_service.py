import aiohttp
import os
import logging
from typing import List, Dict, Optional
from huggingface_hub import AsyncInferenceClient
import requests

logger = logging.getLogger(__name__)

class NLPService:
    def __init__(self, token: Optional[str] = None):
        self.token = token or os.getenv("HUGGINGFACE_TOKEN")
        if not self.token:
            raise ValueError("HUGGINGFACE_TOKEN not found in environment or arguments")

        # Performance Optimization: Use requests.Session for connection pooling
        session = requests.Session()
        self.client = AsyncInferenceClient(token=self.token)
        # Note: AsyncInferenceClient uses aiohttp internally, not requests. Let's see if we can optimize it instead.
