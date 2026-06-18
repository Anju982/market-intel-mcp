import os
import logging
import hashlib
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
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
    def __init__(self, persist_dir: str = "./data/ticker_cache", max_l1_size: int = 1000, max_threads: int = 4):
        self.persist_dir = persist_dir
        self.collection = None
        
        # L1 Memory Cache
        self.l1_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self.max_l1_size = max_l1_size
        self.l1_lock = threading.Lock()

        # Synchronization for ChromaDB to avoid SQLite "database is locked" errors
        self.chroma_lock = threading.Lock()

        # Thread pool for offloading synchronous ChromaDB operations
        self.executor = ThreadPoolExecutor(max_workers=max_threads)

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
        Search L1 cache first. If missed, embed `query` and search the collection.
        Return the best matching resolution dict if similarity >= threshold.
        """
        clean_query = query.lower().strip()

        # Fast path: Check L1 memory cache
        with self.l1_lock:
            if clean_query in self.l1_cache:
                logger.info(f"L1 Cache hit for '{clean_query}'")
                # Move to end to mark as recently used
                self.l1_cache.move_to_end(clean_query)
                return self.l1_cache[clean_query]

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

                # Promote to L1 cache
                with self.l1_lock:
                    self.l1_cache[clean_query] = resolution
                    if len(self.l1_cache) > self.max_l1_size:
                        self.l1_cache.popitem(last=False)

                return resolution
                
            return None
        except Exception as e:
            logger.error(f"Cache search error: {e}")
            return None

    def _store_chroma(self, doc_id: str, clean_query: str, metadata: Dict[str, Any]) -> None:
        if not self.collection:
            return
        try:
            with self.chroma_lock:
                self.collection.upsert(
                    ids=[doc_id],
                    documents=[clean_query],
                    metadatas=[metadata]
                )
            logger.info(f"Stored resolution for '{clean_query}' in L2 cache.")
        except Exception as e:
            logger.error(f"Cache L2 store error: {e}")

    def store(self, query: str, resolution: Dict[str, Any]) -> None:
        """
        Store a successful resolution in the cache.
        Sets in L1 immediately, offloads L2 to background thread.
        """
        if not resolution.get("key") or resolution.get("confidence") == "none":
            return
            
        if resolution.get("matched_via") == "failed":
            return

        clean_query = query.lower().strip()

        # Fast path: Store in L1 immediately
        with self.l1_lock:
            self.l1_cache[clean_query] = resolution
            if len(self.l1_cache) > self.max_l1_size:
                self.l1_cache.popitem(last=False)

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
            
            # Offload synchronous ChromaDB upsert
            self.executor.submit(self._store_chroma, doc_id, clean_query, metadata)
        except Exception as e:
            logger.error(f"Cache store offload error: {e}")

    def invalidate(self, key: str) -> int:
        """
        Delete all cached entries where metadata.key == `key` from both L1 and L2.
        """
        count = 0

        # Invalidate L1
        with self.l1_lock:
            to_remove = [k for k, v in self.l1_cache.items() if v.get("key") == key]
            for k in to_remove:
                del self.l1_cache[k]
                count += 1

        if not self.collection:
            return count
            
        try:
            with self.chroma_lock:
                results = self.collection.get(where={"key": key})
                if results["ids"]:
                    self.collection.delete(ids=results["ids"])
                    logger.info(f"Invalidated {len(results['ids'])} entries for key '{key}' in L2")
                    count += len(results["ids"])
            return count
        except Exception as e:
            logger.error(f"Cache invalidation error: {e}")
            return count

    def stats(self) -> Dict[str, Any]:
        """
        Return stats about the cache.
        """
        with self.l1_lock:
            l1_size = len(self.l1_cache)
            
        stats_dict = {
            "l1_cache_entries": l1_size,
            "chromadb_available": CHROMADB_AVAILABLE
        }

        if not self.collection:
            stats_dict["error"] = "Collection not initialized"
        else:
            try:
                with self.chroma_lock:
                    stats_dict["l2_total_entries"] = self.collection.count()
                stats_dict["collection_name"] = "ticker_resolutions"
                stats_dict["persist_dir"] = self.persist_dir
            except Exception as e:
                stats_dict["error"] = f"L2 stats error: {e}"

        return stats_dict
