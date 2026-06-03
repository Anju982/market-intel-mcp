## 2024-05-24 - ChromaDB sync blocking in async loop
**Learning:** ChromaDB operations are synchronous and I/O bound. Calling them directly in an async event loop causes bottlenecks. Using L1 in-memory caches like OrderedDict is beneficial but they aren't thread-safe.
**Action:** Offload blocking DB ops to loop.run_in_executor and protect shared L1 memory with threading.Lock().
