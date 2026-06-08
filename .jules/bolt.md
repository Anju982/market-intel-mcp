## 2025-02-23 - ChromaDB operations block the async event loop

**Learning:** ChromaDB operations in this codebase (like `TickerCache.store` or `upsert`) are synchronous and I/O bound. Calling them directly inside the async event loop (like in `TickerResolver.resolve`) causes significant blocking bottlenecks.

**Action:** Prioritize L1 in-memory LRU caches (e.g., `OrderedDict`). When offloading blocking operations to `asyncio.to_thread` or `loop.run_in_executor` to protect the async event loop, ensure shared in-memory structures are protected with `threading.Lock()` because `OrderedDict` is not thread-safe.
