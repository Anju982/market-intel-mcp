
## 2024-05-24 - Synchronous ChromaDB blocking async loop in TickerResolver
**Learning:** ChromaDB operations in this codebase (`TickerCache.store` and `search`) are synchronous. Calling them directly in the async `resolve` loop without an executor or short-circuit cache blocked the main thread severely, making 200 simple symbol hits take ~79 seconds.
**Action:** Always wrap `ChromaDB` disk/network calls in `run_in_executor` and add an in-memory L1 LRU cache (`OrderedDict`) to short-circuit frequent exact-match requests to prevent vector DB thrashing.
