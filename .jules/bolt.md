## 2024-06-10 - ChromaDB sync bottleneck

**Learning:** ChromaDB operations in this codebase are synchronous and I/O bound. Calling them directly (or even inside `run_in_executor`) for cache lookups causes significant blocking bottlenecks in an async event loop environment, slowing down the system dramatically under load.

**Action:** Added an `OrderedDict` L1 in-memory cache wrapped with `threading.Lock()` to intercept lookups immediately without disk I/O. Future optimizations offloading to threads should remember to protect shared memory with threading locks.
