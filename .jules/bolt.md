## 2024-06-19 - Concurrent cache locks

**Learning:** When using both an in-memory L1 cache and a persistent L2 cache (ChromaDB), using a single lock for both fast in-memory operations and slow database I/O creates a significant bottleneck. Fast L1 reads get blocked waiting for background L2 writes to complete.

**Action:** Always use separate locks (`_l1_lock` and `_l2_lock`) when mixing fast synchronous state with slow I/O bound state to maximize concurrency.
