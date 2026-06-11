import os
import logging
import hashlib
from datetime import datetime
from typing import Dict, Any, Optional
import threading
from collections import OrderedDict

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
        
        # L1 Cache (In-Memory LRU)
        self.l1_cache = OrderedDict()
        self.l1_lock = threading.Lock()
        self.max_l1_size = max_l1_size

        # L2 Cache (ChromaDB)
        self.db_lock = threading.Lock()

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

        # 1. Check L1 Cache
        with self.l1_lock:
            if clean_query in self.l1_cache:
                self.l1_cache.move_to_end(clean_query)
                logger.info(f"L1 Cache hit for '{clean_query}'")
                return self.l1_cache[clean_query]

        if not self.collection:
            return None
            
        try:
            with self.db_lock:
                results = self.collection.query(
                    query_texts=[clean_query],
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
                logger.info(f"L2 Cache hit for '{clean_query}' (similarity: {similarity:.4f})")

                # Promote to L1
                with self.l1_lock:
                    self.l1_cache[clean_query] = resolution
                    if len(self.l1_cache) > self.max_l1_size:
                        self.l1_cache.popitem(last=False)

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

        # 1. Update L1
        with self.l1_lock:
            self.l1_cache[clean_query] = resolution
            if len(self.l1_cache) > self.max_l1_size:
                self.l1_cache.popitem(last=False)

        # 2. Update L2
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
            
            with self.db_lock:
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
        invalidated_count = 0

        # 1. Invalidate L1
        with self.l1_lock:
            keys_to_remove = [k for k, v in self.l1_cache.items() if v.get("key") == key]
            for k in keys_to_remove:
                del self.l1_cache[k]
                invalidated_count += 1

        # 2. Invalidate L2
        if not self.collection:
            return invalidated_count
            
        try:
            with self.db_lock:
                results = self.collection.get(where={"key": key})
                if results["ids"]:
                    self.collection.delete(ids=results["ids"])
                    logger.info(f"Invalidated {len(results['ids'])} L2 entries for key '{key}'")
                    invalidated_count += len(results["ids"])
            return invalidated_count
        except Exception as e:
            logger.error(f"Cache invalidation error: {e}")
            return 0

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
