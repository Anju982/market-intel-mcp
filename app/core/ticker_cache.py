import os
import logging
import hashlib
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import ThreadPoolExecutor
from collections import OrderedDict
from datetime import datetime
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
import threading
from collections import OrderedDict
from datetime import datetime
from collections import OrderedDict
from typing import Dict, Any, Optional
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import threading
from collections import OrderedDict
from collections import OrderedDict
import threading
import asyncio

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
    def __init__(self, persist_dir: str = "./data/ticker_cache", l1_max_size: int = 1000):
        self.persist_dir = persist_dir
        self.collection = None
        self.l1_cache = OrderedDict()
        self.l1_max_size = l1_max_size
        self.l1_lock = threading.Lock()
        self.db_lock = threading.Lock()
        self.executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ChromaIO")
    def __init__(self, persist_dir: str = "./data/ticker_cache", max_l1_size: int = 1000):
    def __init__(self, persist_dir: str = "./data/ticker_cache", l1_capacity: int = 1000, max_workers: int = 4):
    def __init__(self, persist_dir: str = "./data/ticker_cache", l1_capacity: int = 1000):
    def __init__(self, persist_dir: str = "./data/ticker_cache", max_l1_size: int = 1000):
    def __init__(self, persist_dir: str = "./data/ticker_cache", l1_max_size: int = 1000):
        self.persist_dir = persist_dir
        self.collection = None
        self.l1_cache = OrderedDict()
        self.l1_capacity = 1000
        self.l1_lock = threading.Lock()
        self.db_lock = threading.Lock()
        self.executor = ThreadPoolExecutor(max_workers=5, thread_name_prefix="ticker_cache_db")
        self.l1_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self.l1_lock = threading.Lock()
        self.l1_max_size = l1_max_size
    def __init__(self, persist_dir: str = "./data/ticker_cache", max_l1_size: int = 1000):
        self.persist_dir = persist_dir
        self.collection = None
        self.max_l1_size = max_l1_size
        self.l1_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self._l1_cache = OrderedDict()
        self._l1_lock = threading.Lock()
        self.max_l1_size = max_l1_size
    def __init__(self, persist_dir: str = "./data/ticker_cache", l1_capacity: int = 1000):
        self.persist_dir = persist_dir
        self.collection = None
        self._l1_lock = threading.Lock()
        self._l2_lock = threading.Lock()
        self._l1_cache = OrderedDict()
        self._max_l1_size = 1000
        self._executor = ThreadPoolExecutor(max_workers=2)
        self.l1_cache = OrderedDict()
        self.l1_max_size = 1000
        self.l1_lock = threading.Lock()
        
        # L1 Memory Cache
        self.l1_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self.max_l1_size = max_l1_size
        self.l1_lock = threading.Lock()

        # Synchronization for ChromaDB to avoid SQLite "database is locked" errors
        self.chroma_lock = threading.Lock()

        # Thread pool for offloading synchronous ChromaDB operations
        self.executor = ThreadPoolExecutor(max_workers=max_threads)
        self.l1_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self.max_l1_size = max_l1_size
        self.l1_lock = threading.Lock()
        self.db_lock = threading.Lock()
        self.executor = ThreadPoolExecutor(max_workers=2)
        # Thread pool to offload ChromaDB upserts
        self.executor = ThreadPoolExecutor(max_workers=max_workers)

        # Thread-safe L1 memory cache
        self.l1_cache = OrderedDict()
        self.l1_capacity = l1_capacity
        self.l1_lock = threading.Lock()

        # Dedicated lock for ChromaDB operations to avoid SQLite "database is locked" errors
        self.db_lock = threading.Lock()
        # L1 Cache configurations
        self.l1_capacity = l1_capacity
        self.l1_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self.l1_lock = threading.Lock()

        # Thread pool and lock for L2 (ChromaDB) operations
        self.l2_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="TickerCacheL2")
        self.l2_lock = threading.Lock()
        # L1 Cache setup
        self.l1_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self.l1_capacity = l1_capacity
        self.l1_lock = threading.Lock()

        # ChromaDB lock to prevent SQLite "database is locked" errors
        self.chroma_lock = threading.Lock()
        # L1 Cache (In-Memory LRU)
        self.l1_cache = OrderedDict()
        self.l1_lock = threading.Lock()
        self.max_l1_size = max_l1_size

        # L2 Cache (ChromaDB)
        self.db_lock = threading.Lock()
        self._l1_cache = OrderedDict()
        self._l1_lock = threading.Lock()
        self._l1_max_size = 1000
        self._chroma_write_lock = threading.Lock()
        self.l1_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self.l1_lock = threading.Lock()
        self.max_l1_size = 1000
        # L1 Memory Cache (LRU)
        self._l1_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self._lock = threading.Lock()
        self.max_l1_size = max_l1_size
        # L1 Memory Cache
        self.l1_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self.l1_lock = threading.Lock()
        self.max_l1_size = max_l1_size
        # L1 Memory Cache (LRU)
        self._l1_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self.l1_capacity = l1_capacity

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
    def get_l1(self, query: str) -> Optional[Dict[str, Any]]:
        clean_query = query.lower().strip()
        with self._l1_lock:
            if clean_query in self._l1_cache:
                self._l1_cache.move_to_end(clean_query)
                res = dict(self._l1_cache[clean_query])
                res["matched_via"] = "vector_cache"
                logger.info(f"L1 Cache hit for '{query}'")
                return res
        return None

    def search(self, query: str, threshold: float = 0.65) -> Optional[Dict[str, Any]]:
        """
        Search L1 cache first. If missed, embed `query` and search the collection.
        Search L1 in-memory cache first. If not found, embed `query` and search
        the collection. Return the best matching resolution dict if similarity >= threshold.
        """
        clean_query = query.lower().strip()

        # 1. Check L1 Cache
        with self.l1_lock:
            if clean_query in self.l1_cache:
                self.l1_cache.move_to_end(clean_query) # LRU bump
                logger.info(f"L1 Cache hit for '{clean_query}'")
                return self.l1_cache[clean_query]

        if not self.collection:
            return None
            
        # 2. Check L2 ChromaDB
        Check L1 in-memory cache first.
        If missed, embed `query` and search the collection.
        First check L1 in-memory cache. If not found, embed `query` and search the collection.
        Search L1 memory cache first, then embed `query` and search the collection.
        Search the L1 memory cache first, then fall back to ChromaDB vector search.
        Return the best matching resolution dict if similarity >= threshold.
        """
        clean_query = query.lower().strip()

        # 1. L1 Cache Check
        with self._l1_lock:
            if clean_query in self._l1_cache:
                resolution = self._l1_cache[clean_query]
                self._l1_cache.move_to_end(clean_query)
                logger.info(f"L1 Cache hit for '{clean_query}'")
                return resolution

        if not self.collection:
            return None
            
        # 2. L2 ChromaDB Check
        try:
            with self._l2_lock:
        # Fast path: Check L1 memory cache
        with self.l1_lock:
            if clean_query in self.l1_cache:
                logger.info(f"L1 Cache hit for '{clean_query}'")
                # Move to end to mark as recently used
                self.l1_cache.move_to_end(clean_query)
                return self.l1_cache[clean_query]

        # 1. Check L1 Cache first (Fast path, entirely in-memory)
        with self.l1_lock:
            if clean_query in self.l1_cache:
                # Move to end to mark as recently used (LRU)
                resolution = self.l1_cache.pop(clean_query)
                self.l1_cache[clean_query] = resolution
        with self.l1_lock:
            if clean_query in self.l1_cache:
                self.l1_cache.move_to_end(clean_query)
                return self.l1_cache[clean_query]

        # 1. Check L1 Cache
        with self.l1_lock:
            if clean_query in self.l1_cache:
                resolution = self.l1_cache[clean_query]
                self.l1_cache.move_to_end(clean_query) # LRU bump
                logger.debug(f"L1 Cache hit for '{clean_query}'")
                return resolution

        # 2. Check L2 Cache (ChromaDB)
                # Move to end to mark as recently used
        # L1 Cache check
        with self.l1_lock:
            if clean_query in self.l1_cache:
                self.l1_cache.move_to_end(clean_query)
                logger.info(f"L1 Cache hit for '{clean_query}'")
                return self.l1_cache[clean_query]

        with self.l1_lock:
            if clean_query in self.l1_cache:
                self.l1_cache.move_to_end(clean_query)
                logger.debug(f"L1 Cache hit for '{clean_query}'")
                return self.l1_cache[clean_query]

        # Check L1 Cache first
        with self._lock:
            if clean_query in self._l1_cache:
                self._l1_cache.move_to_end(clean_query)
                logger.info(f"L1 Cache hit for '{clean_query}'")
                return self._l1_cache[clean_query]

        # 1. Check L1 Cache
        with self.l1_lock:
            if clean_query in self.l1_cache:
                resolution = self.l1_cache[clean_query]
                # Move to end (most recently used)
                self.l1_cache.move_to_end(clean_query)
                logger.debug(f"L1 Cache hit for '{clean_query}'")
                return resolution

        # 2. Check ChromaDB
        with self._l1_lock:
            if clean_query in self._l1_cache:
                self._l1_cache.move_to_end(clean_query)
                return self._l1_cache[clean_query]

        with self.l1_lock:
            if clean_query in self.l1_cache:
                resolution = self.l1_cache.pop(clean_query)
                self.l1_cache[clean_query] = resolution
                logger.info(f"L1 Cache hit for '{query}'")
                return resolution


        # 1. Check L1 Cache
        if clean_query in self._l1_cache:
            # Move to end to maintain LRU
            self._l1_cache.move_to_end(clean_query)
            logger.debug(f"L1 Cache hit for '{clean_query}'")
            return self._l1_cache[clean_query]

        # 2. Check Vector Cache (ChromaDB)
        if not self.collection:
            return None
            
        clean_query = query.lower().strip()

        # 1. Check L1 Cache
        with self.l1_lock:
            if clean_query in self.l1_cache:
                # Move to end to show it was recently used
                self.l1_cache.move_to_end(clean_query)
                logger.info(f"L1 Cache hit for '{clean_query}'")
                return self.l1_cache[clean_query]

        # 2. Check L2 Cache (ChromaDB)
        try:
            with self.db_lock:
                results = self.collection.query(
                    query_texts=[query],
            with self.l2_lock:
            results = self.collection.query(
                query_texts=[clean_query],
                n_results=1,
                include=["metadatas", "distances"]
            )
            with self.chroma_lock:
                results = self.collection.query(
                    query_texts=[query],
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
                with self._l1_lock:
                    self._l1_cache[clean_query] = resolution
                    if len(self._l1_cache) > self._max_l1_size:
                        self._l1_cache.popitem(last=False)
                logger.info(f"L2 Cache hit for '{query}' (similarity: {similarity:.4f})")

                # Promote to L1 cache
                with self.l1_lock:
                    self.l1_cache[clean_query] = resolution
                    if len(self.l1_cache) > self.max_l1_size:
                        self.l1_cache.popitem(last=False)
                logger.info(f"L2 Cache hit for '{clean_query}' (similarity: {similarity:.4f})")
                self._update_l1(clean_query, resolution)

                # Promote to L1 Cache
                with self.l1_lock:
                    self.l1_cache[clean_query] = resolution
                    if len(self.l1_cache) > self.l1_capacity:
                        # Pop the oldest (least recently used)
                        self.l1_cache.popitem(last=False)
                logger.info(f"L2 Cache hit for '{query}' (similarity: {similarity:.4f})")

                # Promote to L1
                with self.l1_lock:
                    self.l1_cache[clean_query] = resolution
                    if len(self.l1_cache) > self.l1_max_size:
                        self.l1_cache.popitem(last=False)
                    if len(self.l1_cache) > self.l1_capacity:
                        self.l1_cache.popitem(last=False)
                logger.info(f"L2 Cache hit for '{clean_query}' (similarity: {similarity:.4f})")

                # Promote to L1
                logger.info(f"L2 Cache hit for '{query}' (similarity: {similarity:.4f})")

                # Update L1 cache
                with self._lock:
                    self._l1_cache[clean_query] = resolution
                    if len(self._l1_cache) > self.max_l1_size:
                        self._l1_cache.popitem(last=False)
                logger.info(f"Cache hit for '{query}' (similarity: {similarity:.4f})")

                # Promote to L1
                clean_query = query.lower().strip()
                with self._l1_lock:
                    self._l1_cache[clean_query] = resolution
                    self._l1_cache.move_to_end(clean_query)
                    if len(self._l1_cache) > self._l1_max_size:
                        self._l1_cache.popitem(last=False)
                # Backfill L1 cache
                with self.l1_lock:
                    self.l1_cache[clean_query] = resolution
                    if len(self.l1_cache) > self.l1_max_size:
                        self.l1_cache.popitem(last=False)
                # Promote to L1 cache
                with self.l1_lock:
                    self.l1_cache[clean_query] = resolution
                    self.l1_cache.move_to_end(clean_query)
                    if len(self.l1_cache) > self.max_l1_size:
                        self.l1_cache.popitem(last=False)
                # Backfill L1 Cache
                with self.l1_lock:
                    self.l1_cache[clean_query] = resolution
                    if len(self.l1_cache) > self.max_l1_size:
                        self.l1_cache.popitem(last=False)
                # Update L1 cache on vector cache hit
                self._l1_cache[clean_query] = resolution
                if len(self._l1_cache) > self.l1_capacity:
                    self._l1_cache.popitem(last=False)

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
        Store a successful resolution in L1 cache immediately, and
        offload ChromaDB storage to a background thread.
        Store a successful resolution in the L1 cache and ChromaDB.
        """
        if not resolution.get("key") or resolution.get("confidence") == "none":
            return
            
        if resolution.get("matched_via") == "failed":
            return

        clean_query = query.lower().strip()

        # Update L1 Cache synchronously
        with self._l1_lock:
            self._l1_cache[clean_query] = resolution
            if len(self._l1_cache) > self._max_l1_size:
                self._l1_cache.popitem(last=False)
        # Fast path: Store in L1 immediately
        # Update L1
        self._update_l1(clean_query, resolution)

        if not self.collection:
            return

        # Offload L2 ChromaDB write to avoid blocking async loop
        def _write_to_chroma():
        self.executor.submit(self._store_l2, clean_query, resolution)

    def _store_l2(self, clean_query: str, resolution: Dict[str, Any]) -> None:
        try:

        # 1. Store in L1 immediately (O(1) synchronous)
        # 1. Update L1 Cache immediately (synchronous)
        with self.l1_lock:
            # Remove if exists to move to end (LRU)
            if clean_query in self.l1_cache:
                del self.l1_cache[clean_query]
        # Update L1 Cache synchronously (fast)
        with self.l1_lock:
            self.l1_cache[clean_query] = resolution
            if len(self.l1_cache) > self.l1_capacity:
                self.l1_cache.popitem(last=False)

        # 2. Offload ChromaDB L2 upsert (I/O bound)
        self.executor.submit(self._async_upsert, clean_query, resolution)

    def _async_upsert(self, clean_query: str, resolution: Dict[str, Any]) -> None:
        try:
        # 2. Offload ChromaDB write to thread pool
        if self.collection:
            self.l2_executor.submit(self._store_l2, clean_query, resolution)

    def _store_l2(self, clean_query: str, resolution: Dict[str, Any]) -> None:
        """Internal method to perform blocking ChromaDB write."""
        try:
        if not self.collection:
            return

        def _db_store():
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

                with self._l2_lock:
                with self.db_lock:
                with self.chroma_lock:
                    self.collection.upsert(
                        ids=[doc_id],
                        documents=[clean_query],
                        metadatas=[metadata]
                    )
                logger.info(f"Stored resolution for '{clean_query}' in L2 cache.")
            except Exception as e:
                logger.error(f"Cache store error: {e}")

        # Don't offload if running tests to prevent race conditions
        if os.environ.get("PYTEST_CURRENT_TEST"):
            _write_to_chroma()
        else:
            self._executor.submit(_write_to_chroma)
                logger.info(f"Stored resolution for '{clean_query}' in DB cache.")
            except Exception as e:
                logger.error(f"Cache DB store error: {e}")

        try:
            loop = asyncio.get_running_loop()
            loop.run_in_executor(self.executor, _db_store)
        except RuntimeError:
            # Fallback if no running event loop
            self.executor.submit(_db_store)
                logger.info(f"Stored resolution for '{clean_query}' in L2 cache.")
            except Exception as e:
                logger.error(f"L2 Cache store error: {e}")

        threading.Thread(target=_upsert_l2, daemon=True).start()
        # 1. Update L1
        with self.l1_lock:
            self.l1_cache[clean_query] = resolution
            if len(self.l1_cache) > self.max_l1_size:
                self.l1_cache.popitem(last=False)

        if not self.collection:
            return

        try:
        # 2. Update L2
        if not self.collection:
            return

        try:
        with self._l1_lock:
            self._l1_cache[clean_query] = resolution
            self._l1_cache.move_to_end(clean_query)
            if len(self._l1_cache) > self._l1_max_size:

        # Update L1 cache
        with self.l1_lock:
            self.l1_cache[clean_query] = resolution
            if len(self.l1_cache) > self.l1_max_size:
                self.l1_cache.popitem(last=False)

        if not self.collection:
            return

        # Offload L2 update
        self.executor.submit(self._store_chromadb_async, clean_query, resolution)

    def _store_chromadb_async(self, clean_query: str, resolution: Dict[str, Any]) -> None:
        try:
        try:
        # Update L1 Cache
        with self.l1_lock:
            self.l1_cache[clean_query] = resolution
            self.l1_cache.move_to_end(clean_query)
            if len(self.l1_cache) > self.max_l1_size:
                self.l1_cache.popitem(last=False)

        if not self.collection:
            return

        try:
        try:
        with self._lock:
            self._l1_cache[clean_query] = resolution
            if len(self._l1_cache) > self.max_l1_size:
                self._l1_cache.popitem(last=False)

        if not self.collection:
            return

        # Offload ChromaDB I/O if event loop is running
        try:
            loop = asyncio.get_running_loop()
            loop.run_in_executor(None, self._store_chroma, clean_query, resolution)
        except RuntimeError:
            self._store_chroma(clean_query, resolution)

    def _store_chroma(self, clean_query: str, resolution: Dict[str, Any]) -> None:
        try:
        try:
        # 1. Store in L1 Cache
        with self.l1_lock:
            self.l1_cache[clean_query] = resolution
            if len(self.l1_cache) > self.max_l1_size:
                self.l1_cache.popitem(last=False)

        # 2. Store in ChromaDB
        if not self.collection:
            return

        try:
        # Update L1 cache
        self._l1_cache[clean_query] = resolution
        if len(self._l1_cache) > self.l1_capacity:
            self._l1_cache.popitem(last=False)

        try:
            clean_query = query.lower().strip()

            with self._l1_lock:
                self._l1_cache[clean_query] = resolution
                self._l1_cache.move_to_end(clean_query)
                if len(self._l1_cache) > self.max_l1_size:
                    self._l1_cache.popitem(last=False)
            # L1 Cache handling
            with self.l1_lock:
                if clean_query in self.l1_cache:
                    existing = self.l1_cache[clean_query]
                    if existing.get("key") == resolution.get("key"):
                        return # Redundant store, skip disk I/O
                    self.l1_cache.pop(clean_query)

                self.l1_cache[clean_query] = resolution
                if len(self.l1_cache) > self.l1_max_size:
                    self.l1_cache.popitem(last=False)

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
            with self.db_lock:
            with self.l2_lock:
            with self.db_lock:
            with self._chroma_write_lock:
                self.collection.upsert(
                    ids=[doc_id],
                    documents=[clean_query],
                    metadatas=[metadata]
                )
            logger.info(f"Stored resolution for '{clean_query}' in L2 cache.")
        except Exception as e:
            logger.error(f"ChromaDB store error for '{clean_query}': {e}")

    def invalidate(self, key: str) -> int:
        """
        Delete all cached entries where metadata.key == `key` from both L1 and L2.
        """
        # Invalidate L1
        with self.l1_lock:
            to_remove = [q for q, res in self.l1_cache.items() if res.get("key") == key]
            for q in to_remove:
                del self.l1_cache[q]

        if not self.collection:
            return len(to_remove)
            
        # Invalidate L2
        except Exception as e:
            logger.error(f"L2 Cache store error: {e}")
            logger.info(f"Stored resolution for '{clean_query}' in cache.")
        except Exception as e:
            logger.error(f"L2 cache store error: {e}")

    def invalidate(self, key: str) -> int:
        """
        Delete all cached entries where metadata.key == `key` from both L1 and Vector cache.
        """
        # Invalidate in L1
        with self._l1_lock:
            keys_to_delete = [q for q, res in self._l1_cache.items() if res.get("key") == key]
            for q in keys_to_delete:
                del self._l1_cache[q]

        if not self.collection:
            return len(keys_to_delete)
            
        # Invalidate in L2
        try:
            with self._l2_lock:
                results = self.collection.get(where={"key": key})
                if results["ids"]:
                    self.collection.delete(ids=results["ids"])
                    logger.info(f"Invalidated {len(results['ids'])} entries for key '{key}'")
                    return len(results["ids"])
            return len(keys_to_delete)
        except Exception as e:
            logger.error(f"Cache invalidation error: {e}")
            return len(keys_to_delete)
        with self.l1_lock:
            keys_to_remove = [k for k, v in self.l1_cache.items() if v.get("key") == key]
            for k in keys_to_remove:
                del self.l1_cache[k]

        if not self.collection:
            return len(keys_to_remove)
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
        with self.l1_lock:
            to_remove = [q for q, res in self.l1_cache.items() if res.get("key") == key]
            for q in to_remove:
                del self.l1_cache[q]

        count = 0

        # 1. Remove from L1
        with self.l1_lock:
            to_remove = [k for k, v in self.l1_cache.items() if v.get("key") == key]
            for k in to_remove:
                del self.l1_cache[k]
                count += 1

        if not self.collection:
            return count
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
            
        # 1. Invalidate L1 Cache
        with self.l1_lock:
            keys_to_delete = [q for q, res in self.l1_cache.items() if res.get("key") == key]
            for k in keys_to_delete:
                del self.l1_cache[k]

        # 2. Invalidate L2 Cache
        try:
            with self.db_lock:
                results = self.collection.get(where={"key": key})
                if results["ids"]:
                    self.collection.delete(ids=results["ids"])
                    logger.info(f"Invalidated {len(results['ids'])} entries for key '{key}'")
                    return len(results["ids"])
            return 0
                    logger.info(f"Invalidated {len(results['ids'])} L2 entries for key '{key}'")
                    invalidated_count += len(results["ids"])
            return invalidated_count
        with self._l1_lock:
            to_remove = [k for k, v in self._l1_cache.items() if v.get("key") == key]
            for k in to_remove:
                del self._l1_cache[k]

        if not self.collection:
            return len(to_remove)
        deleted_count = 0

        # Invalidate from L1
        with self.l1_lock:
            keys_to_delete = [q for q, res in self.l1_cache.items() if res.get("key") == key]
            for k in keys_to_delete:
                del self.l1_cache[k]
                deleted_count += 1

        if not self.collection:
            return deleted_count
        with self.l1_lock:
            to_remove = [q for q, res in self.l1_cache.items() if res.get("key") == key]
            for q in to_remove:
                del self.l1_cache[q]

        if not self.collection:
            return len(to_remove) if 'to_remove' in locals() else 0
            # L1 cache maps query -> resolution. We need to find items with resolution["key"] == key
            keys_to_delete = [q for q, res in self.l1_cache.items() if res.get("key") == key]
            for q in keys_to_delete:
                del self.l1_cache[q]

        if not self.collection:
            return len(keys_to_delete) if 'keys_to_delete' in locals() else 0
        # Invalidate L1 Cache
        with self._lock:
            keys_to_remove = [k for k, v in self._l1_cache.items() if v.get("key") == key]
            for k in keys_to_remove:
                del self._l1_cache[k]

        if not self.collection:
            return len(keys_to_remove) if 'keys_to_remove' in locals() else 0
        count = 0
        # 1. Invalidate in L1 Cache
        with self.l1_lock:
            keys_to_delete = [k for k, v in self.l1_cache.items() if v.get("key") == key]
            for k in keys_to_delete:
                del self.l1_cache[k]
                count += 1

        # 2. Invalidate in ChromaDB
        if not self.collection:
            return count
        with self._l1_lock:
            keys_to_remove = [k for k, v in self._l1_cache.items() if v.get("key") == key]
            for k in keys_to_remove:
                del self._l1_cache[k]
        # Invalidate L1 cache
        with self.l1_lock:
            keys_to_delete = [q for q, res in self.l1_cache.items() if res.get("key") == key]
            for q in keys_to_delete:
                del self.l1_cache[q]
        keys_to_delete = [k for k, v in self._l1_cache.items() if v.get("key") == key]
        for k in keys_to_delete:
            del self._l1_cache[k]

        if not self.collection:
            return len(keys_to_delete)
            
        self.executor.submit(self._invalidate_l2, key)
        return len(keys_to_remove)

    def _invalidate_l2(self, key: str) -> None:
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
            with self.db_lock:
                results = self.collection.get(where={"key": key})
                if results["ids"]:
                    self.collection.delete(ids=results["ids"])
                    logger.info(f"Invalidated {len(results['ids'])} entries for key '{key}'")
                    return len(results["ids"])
            return 0
                    logger.info(f"Invalidated {len(results['ids'])} entries for key '{key}' in L2")
        except Exception as e:
            logger.error(f"Cache invalidation error: {e}")
                    logger.info(f"Invalidated {len(results['ids'])} entries for key '{key}'")
                    return len(results["ids"])
            return 0
            results = self.collection.get(where={"key": key})
            if results["ids"]:
                self.collection.delete(ids=results["ids"])
                logger.info(f"Invalidated {len(results['ids'])} entries for key '{key}'")
                deleted_count += len(results["ids"])
            return deleted_count
        except Exception as e:
            logger.error(f"Cache invalidation error: {e}")
            return deleted_count
                return len(results["ids"])
            return len(keys_to_remove) if 'keys_to_remove' in locals() else 0
        except Exception as e:
            logger.error(f"Cache invalidation error: {e}")
            return len(keys_to_remove) if 'keys_to_remove' in locals() else 0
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
        l1_size = 0
        with self.l1_lock:
            l1_size = len(self.l1_cache)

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
        stats = {
            "l1_cache_size": len(self.l1_cache),
            "max_l1_size": self.max_l1_size,
        if not self.collection:
            return {
                "error": "Collection not initialized",
                "chromadb_available": CHROMADB_AVAILABLE,
                "l1_entries": l1_size
            }

        with self.db_lock:
            db_count = self.collection.count()
            
        return {
            "total_entries": db_count,
            "l1_entries": l1_size,
            "total_entries": self.collection.count(),
            "l1_cache_size": len(self._l1_cache),
            "collection_name": "ticker_resolutions",
            "persist_dir": self.persist_dir,
            "chromadb_available": CHROMADB_AVAILABLE
        }

        if self.collection:
            stats.update({
                "chroma_total_entries": self.collection.count(),
                "collection_name": "ticker_resolutions",
                "persist_dir": self.persist_dir
            })
        else:
            stats["chroma_error"] = "Collection not initialized"

        return stats
