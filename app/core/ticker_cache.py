import os
import logging
import hashlib
from datetime import datetime
from typing import Dict, Any, Optional
from collections import OrderedDict
import threading

logger = logging.getLogger(__name__)

try:
    import chromadb
    from chromadb.utils import embedding_functions
    CHROMADB_AVAILABLE = True
except ImportError:
    logger.warning("chromadb not installed. Vector cache will be disabled.")
    CHROMADB_AVAILABLE = False

class TickerCache:
    def __init__(self, persist_dir: str = "./data/ticker_cache", max_l1_size: int = 1000):
        self.persist_dir = persist_dir
        self.collection = None
        
        # L1 Memory Cache (LRU)
        self._l1_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self._lock = threading.Lock()
        self.max_l1_size = max_l1_size

        if not CHROMADB_AVAILABLE:
            return

        if not os.path.exists(persist_dir):
            os.makedirs(persist_dir, exist_ok=True)
            
        try:
            self.client = chromadb.PersistentClient(path=persist_dir)
            self.emb_fn = embedding_functions.DefaultEmbeddingFunction()
            self.collection = self.client.get_or_create_collection(
                name="ticker_resolutions",
                embedding_function=self.emb_fn,
                metadata={"hnsw:space": "cosine"}
            )
            logger.info(f"TickerCache initialized at {persist_dir}")
        except Exception as e:
            logger.error(f"Failed to initialize ChromaDB: {e}")
            self.collection = None

    def search(self, query: str, threshold: float = 0.65) -> Optional[Dict[str, Any]]:
        """
        Embed `query` and search the collection.
        Return the best matching resolution dict if similarity >= threshold.
        """
        clean_query = query.lower().strip()

        # Check L1 Cache first
        with self._lock:
            if clean_query in self._l1_cache:
                self._l1_cache.move_to_end(clean_query)
                logger.info(f"L1 Cache hit for '{clean_query}'")
                return self._l1_cache[clean_query]

        if not self.collection:
            return None
            
        try:
            results = self.collection.query(
                query_texts=[query],
                n_results=1,
                include=["metadatas", "distances"]
            )
            
            if not results["ids"] or not results["ids"][0]:
                return None
                
            distance = results["distances"][0][0]
            # ChromaDB cosine distance is 0 to 2 (0 is identical)
            similarity = 1.0 - distance
            
            if similarity >= threshold:
                metadata = results["metadatas"][0][0]
                resolution = {
                    "key": metadata.get("key"),
                    "display": metadata.get("display"),
                    "yf": metadata.get("yf"),
                    "fh": metadata.get("fh"),
                    "confidence": metadata.get("confidence"),
                    "matched_via": "vector_cache"
                }
                logger.info(f"L2 Cache hit for '{query}' (similarity: {similarity:.4f})")

                # Update L1 cache
                with self._lock:
                    self._l1_cache[clean_query] = resolution
                    if len(self._l1_cache) > self.max_l1_size:
                        self._l1_cache.popitem(last=False)

                return resolution
                
            return None
        except Exception as e:
            logger.error(f"Cache search error: {e}")
            return None

    def store(self, query: str, resolution: Dict[str, Any]) -> None:
        """
        Store a successful resolution in the cache.
        """
        if not resolution.get("key") or resolution.get("confidence") == "none":
            return
            
        if resolution.get("matched_via") == "failed":
            return

        clean_query = query.lower().strip()

        # Update L1 Cache
        with self._lock:
            self._l1_cache[clean_query] = resolution
            if len(self._l1_cache) > self.max_l1_size:
                self._l1_cache.popitem(last=False)

        if not self.collection:
            return

        try:
            doc_id = hashlib.sha256(clean_query.encode()).hexdigest()[:16]
            
            metadata = {
                "key": str(resolution.get("key", "")),
                "display": str(resolution.get("display", "")),
                "yf": str(resolution.get("yf", "")),
                "fh": str(resolution.get("fh", "")),
                "confidence": str(resolution.get("confidence", "")),
                "matched_via": str(resolution.get("matched_via", "")),
                "stored_at": datetime.now().isoformat()
            }
            
            self.collection.upsert(
                ids=[doc_id],
                documents=[clean_query],
                metadatas=[metadata]
            )
            logger.info(f"Stored resolution for '{clean_query}' in cache.")
        except Exception as e:
            logger.error(f"Cache store error: {e}")

    def invalidate(self, key: str) -> int:
        """
        Delete all cached entries where metadata.key == `key`.
        """
        # Invalidate L1 Cache
        with self._lock:
            keys_to_remove = [k for k, v in self._l1_cache.items() if v.get("key") == key]
            for k in keys_to_remove:
                del self._l1_cache[k]

        if not self.collection:
            return len(keys_to_remove) if 'keys_to_remove' in locals() else 0
            
        try:
            results = self.collection.get(where={"key": key})
            if results["ids"]:
                self.collection.delete(ids=results["ids"])
                logger.info(f"Invalidated {len(results['ids'])} entries for key '{key}'")
                return len(results["ids"])
            return len(keys_to_remove) if 'keys_to_remove' in locals() else 0
        except Exception as e:
            logger.error(f"Cache invalidation error: {e}")
            return len(keys_to_remove) if 'keys_to_remove' in locals() else 0

    def stats(self) -> Dict[str, Any]:
        """
        Return stats about the cache.
        """
        if not self.collection:
            return {"error": "Collection not initialized", "chromadb_available": CHROMADB_AVAILABLE}
            
        return {
            "total_entries": self.collection.count(),
            "collection_name": "ticker_resolutions",
            "persist_dir": self.persist_dir,
            "chromadb_available": CHROMADB_AVAILABLE
        }
