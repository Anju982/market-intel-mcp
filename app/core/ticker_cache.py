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
    def __init__(self, persist_dir: str = "./data/ticker_cache", l1_capacity: int = 1000):
        self.persist_dir = persist_dir
        self.collection = None
        
        # L1 Cache setup
        self.l1_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self.l1_capacity = l1_capacity
        self.l1_lock = threading.Lock()

        # ChromaDB lock to prevent SQLite "database is locked" errors
        self.chroma_lock = threading.Lock()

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
                resolution = self.l1_cache[clean_query]
                self.l1_cache.move_to_end(clean_query) # LRU bump
                logger.debug(f"L1 Cache hit for '{clean_query}'")
                return resolution

        # 2. Check L2 Cache (ChromaDB)
        if not self.collection:
            return None
            
        try:
            with self.chroma_lock:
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

                # Promote to L1
                with self.l1_lock:
                    self.l1_cache[clean_query] = resolution
                    if len(self.l1_cache) > self.l1_capacity:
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

        # Update L1 Cache synchronously (fast)
        with self.l1_lock:
            self.l1_cache[clean_query] = resolution
            if len(self.l1_cache) > self.l1_capacity:
                self.l1_cache.popitem(last=False)

        if not self.collection:
            return

        # Offload L2 (ChromaDB) to background thread
        def _upsert_l2():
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

                with self.chroma_lock:
                    self.collection.upsert(
                        ids=[doc_id],
                        documents=[clean_query],
                        metadatas=[metadata]
                    )
                logger.info(f"Stored resolution for '{clean_query}' in L2 cache.")
            except Exception as e:
                logger.error(f"L2 Cache store error: {e}")

        threading.Thread(target=_upsert_l2, daemon=True).start()

    def invalidate(self, key: str) -> int:
        """
        Delete all cached entries where metadata.key == `key`.
        """
        count = 0

        # 1. Remove from L1
        with self.l1_lock:
            to_remove = [k for k, v in self.l1_cache.items() if v.get("key") == key]
            for k in to_remove:
                del self.l1_cache[k]
                count += 1

        # 2. Remove from L2
        if self.collection:
            try:
                with self.chroma_lock:
                    results = self.collection.get(where={"key": key})
                    if results["ids"]:
                        self.collection.delete(ids=results["ids"])
                        count += len(results["ids"])
                if count > 0:
                    logger.info(f"Invalidated {count} entries for key '{key}'")
            except Exception as e:
                logger.error(f"Cache invalidation error: {e}")

        return count

    def stats(self) -> Dict[str, Any]:
        """
        Return stats about the cache.
        """
        l1_size = 0
        with self.l1_lock:
            l1_size = len(self.l1_cache)
            
        base_stats = {
            "l1_cache_size": l1_size,
            "l1_capacity": self.l1_capacity,
            "chromadb_available": CHROMADB_AVAILABLE
        }

        if not self.collection:
            base_stats["error"] = "Collection not initialized"
            return base_stats

        try:
            with self.chroma_lock:
                l2_size = self.collection.count()
            base_stats.update({
                "total_entries": l2_size,
                "collection_name": "ticker_resolutions",
                "persist_dir": self.persist_dir,
            })
        except Exception as e:
            base_stats["error"] = f"Failed to get L2 stats: {e}"

        return base_stats
