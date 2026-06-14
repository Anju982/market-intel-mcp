import os
import logging
import hashlib
import threading
from datetime import datetime
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

try:
    import chromadb
    from chromadb.utils import embedding_functions
    CHROMADB_AVAILABLE = True
except ImportError:
    logger.warning("chromadb not installed. Vector cache will be disabled.")
    CHROMADB_AVAILABLE = False

class TickerCache:
    def __init__(self, persist_dir: str = "./data/ticker_cache", l1_capacity: int = 1000):
        self.persist_dir = persist_dir
        self.collection = None
        
        # L1 Cache configurations
        self.l1_capacity = l1_capacity
        self.l1_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self.l1_lock = threading.Lock()

        # Thread pool and lock for L2 (ChromaDB) operations
        self.l2_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="TickerCacheL2")
        self.l2_lock = threading.Lock()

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

        # 1. Check L1 Cache first (Fast path, entirely in-memory)
        with self.l1_lock:
            if clean_query in self.l1_cache:
                # Move to end to mark as recently used (LRU)
                resolution = self.l1_cache.pop(clean_query)
                self.l1_cache[clean_query] = resolution
                logger.debug(f"L1 Cache hit for '{clean_query}'")
                return resolution

        # 2. Check L2 Cache (ChromaDB)
        if not self.collection:
            return None
            
        try:
            with self.l2_lock:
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

                # Promote to L1 Cache
                with self.l1_lock:
                    self.l1_cache[clean_query] = resolution
                    if len(self.l1_cache) > self.l1_capacity:
                        # Pop the oldest (least recently used)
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

        # 1. Update L1 Cache immediately (synchronous)
        with self.l1_lock:
            # Remove if exists to move to end (LRU)
            if clean_query in self.l1_cache:
                del self.l1_cache[clean_query]
            self.l1_cache[clean_query] = resolution
            if len(self.l1_cache) > self.l1_capacity:
                self.l1_cache.popitem(last=False)

        # 2. Offload ChromaDB write to thread pool
        if self.collection:
            self.l2_executor.submit(self._store_l2, clean_query, resolution)

    def _store_l2(self, clean_query: str, resolution: Dict[str, Any]) -> None:
        """Internal method to perform blocking ChromaDB write."""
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
            
            with self.l2_lock:
                self.collection.upsert(
                    ids=[doc_id],
                    documents=[clean_query],
                    metadatas=[metadata]
                )
            logger.info(f"Stored resolution for '{clean_query}' in L2 cache.")
        except Exception as e:
            logger.error(f"L2 cache store error: {e}")

    def invalidate(self, key: str) -> int:
        """
        Delete all cached entries where metadata.key == `key`.
        """
        deleted_count = 0

        # 1. Clear from L1 Cache
        with self.l1_lock:
            keys_to_delete = [
                q for q, res in self.l1_cache.items()
                if res.get("key") == key
            ]
            for q in keys_to_delete:
                del self.l1_cache[q]
                deleted_count += 1

        # 2. Clear from L2 Cache
        if not self.collection:
            return deleted_count
            
        try:
            with self.l2_lock:
                results = self.collection.get(where={"key": key})
                if results["ids"]:
                    self.collection.delete(ids=results["ids"])
                    logger.info(f"Invalidated {len(results['ids'])} entries in L2 for key '{key}'")
                    # Count distinct logical deletions (max of L1 vs L2)
                    deleted_count = max(deleted_count, len(results["ids"]))
            return deleted_count
        except Exception as e:
            logger.error(f"Cache invalidation error: {e}")
            return deleted_count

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
