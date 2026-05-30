## 2024-05-31 - [Synchronous ChromaDB I/O in Async Loop]
**Learning:** ChromaDB operations in this codebase (like `TickerCache.store` or `upsert`) are synchronous and I/O bound. Calling them directly inside the async event loop causes significant blocking bottlenecks.
**Action:** Always prioritize an L1 in-memory LRU cache (e.g., `OrderedDict`) before falling back to the vector cache to avoid redundant disk I/O for exact/static matches.
