import os
import logging
import hashlib
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Dict, Any, Optional
import asyncio

logger = logging.getLogger(__name__)

try:
    import chromadb
    from chromadb.utils import embedding_functions
    CHROMADB_AVAILABLE = True
except ImportError:
    logger.warning("chromadb not installed. Vector cache will be disabled.")
    CHROMADB_AVAILABLE = False


DEFAULT_PERSIST_DIR = "./data/ticker_cache"


class TickerCache:
    def __init__(self, persist_dir: Optional[str] = None, max_l1_size: int = 1000, max_threads: int = 2):
        # TICKER_CACHE_DIR lets tests and one-off tooling point at a throwaway
        # directory instead of mutating the live cache under ./data.
        persist_dir = persist_dir or os.getenv("TICKER_CACHE_DIR") or DEFAULT_PERSIST_DIR
        self.persist_dir = persist_dir
        self.collection = None
        
        # L1 Memory Cache (Fastest)
        self.l1_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self.max_l1_size = max_l1_size
        self.l1_lock = threading.Lock()

        # L2 ChromaDB Cache
        self.db_lock = threading.Lock()

        # Background worker for async ChromaDB operations
        self.executor = ThreadPoolExecutor(max_workers=max_threads, thread_name_prefix="TickerCacheIO")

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

    def get_l1(self, query: str) -> Optional[Dict[str, Any]]:
        clean_query = query.lower().strip()
        with self.l1_lock:
            if clean_query in self.l1_cache:
                self.l1_cache.move_to_end(clean_query)
                res = dict(self.l1_cache[clean_query])
                res["matched_via"] = "vector_cache"
                return res
        return None

    def search(self, query: str, threshold: float = 0.65) -> Optional[Dict[str, Any]]:
        clean_query = query.lower().strip()

        # 1. Fast L1 Cache check
        with self.l1_lock:
            if clean_query in self.l1_cache:
                self.l1_cache.move_to_end(clean_query)
                return self.l1_cache[clean_query]

        # 2. Slow L2 Cache check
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
        if not resolution.get("key") or resolution.get("confidence") == "none":
            return
            
        if resolution.get("matched_via") == "failed":
            return

        clean_query = query.lower().strip()

        # 1. Fast L1 cache store
        with self.l1_lock:
            if clean_query in self.l1_cache:
                if self.l1_cache[clean_query].get("key") == resolution.get("key"):
                    self.l1_cache.move_to_end(clean_query)
                    return
                else:
                    self.l1_cache.pop(clean_query)

            self.l1_cache[clean_query] = resolution
            if len(self.l1_cache) > self.max_l1_size:
                self.l1_cache.popitem(last=False)

        # 2. Offload DB Store
        if self.collection:
            self.executor.submit(self._store_chroma, clean_query, resolution)

    def _store_chroma(self, clean_query: str, resolution: Dict[str, Any]) -> None:
        if not self.collection:
            return
            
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

        try:
            with self.db_lock:
                self.collection.upsert(
                    ids=[doc_id],
                    documents=[clean_query],
                    metadatas=[metadata]
                )
        except Exception as e:
            logger.error(f"ChromaDB store error for '{clean_query}': {e}")

    def invalidate(self, key: str) -> int:
        deleted_count = 0

        # 1. Invalidate L1 Cache
        with self.l1_lock:
            keys_to_delete = [q for q, res in self.l1_cache.items() if res.get("key") == key]
            for q in keys_to_delete:
                del self.l1_cache[q]
                deleted_count += 1

        # 2. Invalidate L2 Cache
        if not self.collection:
            return deleted_count
            
        try:
            with self.db_lock:
                results = self.collection.get(where={"key": key})
                if results["ids"]:
                    self.collection.delete(ids=results["ids"])
                    deleted_count = max(deleted_count, len(results["ids"]))
            return deleted_count
        except Exception as e:
            logger.error(f"Cache invalidation error: {e}")
            return deleted_count

    def stats(self) -> Dict[str, Any]:
        with self.l1_lock:
            l1_size = len(self.l1_cache)
            
        stats_dict = {
            "l1_cache_entries": l1_size,
            "max_l1_size": self.max_l1_size,
            "chromadb_available": CHROMADB_AVAILABLE
        }

        if not self.collection:
            stats_dict["error"] = "Collection not initialized"
        else:
            try:
                with self.db_lock:
                    stats_dict["l2_total_entries"] = self.collection.count()
                stats_dict["collection_name"] = "ticker_resolutions"
                stats_dict["persist_dir"] = self.persist_dir
            except Exception as e:
                stats_dict["error"] = f"L2 stats error: {e}"

        return stats_dict
