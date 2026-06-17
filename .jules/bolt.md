## 2024-05-30 - ChromaDB Synchronous I/O Blocking Async Loop

**Learning:** ChromaDB operations (`query`, `upsert`, `delete`) in `app/core/ticker_cache.py` are synchronous and I/O bound. Even when called from within the async methods of `TickerResolver`, these operations block the main async event loop. Furthermore, directly offloading everything to threads without thread pool management can lead to thread exhaustion, and concurrent SQLite access without proper locking can cause `database is locked` errors. `OrderedDict` is not thread-safe.

**Action:**
1. Always prioritize an L1 in-memory fast cache (like `OrderedDict`) for O(1) lookups to avoid hitting ChromaDB entirely for hot queries.
2. Ensure shared in-memory data structures (like the L1 `OrderedDict`) are protected with `threading.Lock()` when accessed by both the main thread and background threads.
3. Offload blocking background writes to a managed thread pool (e.g., `ThreadPoolExecutor`) rather than unmanaged threads.
4. Protect ChromaDB API calls with a dedicated `threading.Lock()` to serialize SQLite access and prevent DB locks.
5. Ensure L2 cache hits are promoted back to L1.