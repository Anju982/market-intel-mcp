import os
import logging
import hashlib
import threading
from datetime import datetime
from typing import Dict, Any, Optional
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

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
        
        self.l1_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self.max_l1_size = max_l1_size
        self.l1_lock = threading.Lock()
        self.db_lock = threading.Lock()
        self.executor = ThreadPoolExecutor(max_workers=2)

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

    def __del__(self):
        if hasattr(self, 'executor'):
            self.executor.shutdown(wait=False)

    def _update_l1(self, query: str, resolution: Dict[str, Any]) -> None:
        clean_query = query.lower().strip()
        with self.l1_lock:
            if clean_query in self.l1_cache:
                self.l1_cache.move_to_end(clean_query)
            self.l1_cache[clean_query] = resolution
            if len(self.l1_cache) > self.max_l1_size:
                self.l1_cache.popitem(last=False)

    def search(self, query: str, threshold: float = 0.65) -> Optional[Dict[str, Any]]:
        """
        Embed `query` and search the collection.
        Return the best matching resolution dict if similarity >= threshold.
        """
        clean_query = query.lower().strip()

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
                self._update_l1(clean_query, resolution)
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
        self._update_l1(clean_query, resolution)

        if not self.collection:
            return

        self.executor.submit(self._store_l2, clean_query, resolution)

    def _store_l2(self, clean_query: str, resolution: Dict[str, Any]) -> None:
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
            logger.info(f"Stored resolution for '{clean_query}' in L2 cache.")
        except Exception as e:
            logger.error(f"Cache store error: {e}")

    def invalidate(self, key: str) -> int:
        """
        Delete all cached entries where metadata.key == `key`.
        """
        with self.l1_lock:
            keys_to_remove = [k for k, v in self.l1_cache.items() if v.get("key") == key]
            for k in keys_to_remove:
                del self.l1_cache[k]

        if not self.collection:
            return len(keys_to_remove)
            
        self.executor.submit(self._invalidate_l2, key)
        return len(keys_to_remove)

    def _invalidate_l2(self, key: str) -> None:
        try:
            with self.db_lock:
                results = self.collection.get(where={"key": key})
                if results["ids"]:
                    self.collection.delete(ids=results["ids"])
                    logger.info(f"Invalidated {len(results['ids'])} entries for key '{key}' in L2")
        except Exception as e:
            logger.error(f"Cache invalidation error: {e}")

    def stats(self) -> Dict[str, Any]:
        """
        Return stats about the cache.
        """
        base_stats = {
            "l1_cache_size": len(self.l1_cache),
            "chromadb_available": CHROMADB_AVAILABLE
        }

        if not self.collection:
            base_stats["error"] = "Collection not initialized"
            return base_stats

        try:
            with self.db_lock:
                l2_count = self.collection.count()
            base_stats.update({
                "l2_total_entries": l2_count,
                "collection_name": "ticker_resolutions",
                "persist_dir": self.persist_dir,
            })
            return base_stats
        except Exception as e:
            base_stats["error"] = f"L2 stats error: {e}"
            return base_stats
