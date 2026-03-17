import os
import logging
from typing import List, Dict, Optional
from huggingface_hub import AsyncInferenceClient

logger = logging.getLogger(__name__)

class NLPService:
    def __init__(self, token: Optional[str] = None):
        self.token = token or os.getenv("HUGGINGFACE_TOKEN")
        if not self.token:
            raise ValueError("HUGGINGFACE_TOKEN not found in environment or arguments")
        self.client = AsyncInferenceClient(token=self.token)
        
        # Model IDs
        self.finbert = "ProsusAI/finbert"
        self.sinbert = "sinhala-nlp/sinhala-sentiment-analysis-sinbert-small"
        self.zero_shot = "facebook/bart-large-mnli"
