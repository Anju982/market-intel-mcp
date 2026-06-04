## 2024-05-18 - Avoid Blocking the Async Event Loop with I/O Cache
**Learning:** Calling ChromaDB's `upsert` in `TickerCache.store` or `TickerCache.search` directly inside an async event loop causes massive blocking bottlenecks. Since `yfinance` caching uses these methods, we need to offload them and add L1 cache. However, `OrderedDict` is not thread-safe.
**Action:** When creating in-memory L1 caches or offloading blocking file operations, ensure thread-safe implementation like using a `threading.Lock()` alongside `asyncio.to_thread` for the heavier vector DB stores.
