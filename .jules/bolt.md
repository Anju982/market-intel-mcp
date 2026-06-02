## 2024-06-02 - Synchronous ChromaDB blocks the async event loop
**Learning:** The ChromaDB vector database is not asynchronous natively. Synchronous `store` and `search` operations from ChromaDB were executed directly in the event loop, causing serious application blocking.
**Action:** When ChromaDB interactions like `.store` or `.search` are triggered during asynchronous processes, they must be wrapped in `loop.run_in_executor`. Also, implement in-memory `OrderedDict` caches (with `threading.Lock()` to protect thread safety during the offloaded tasks) as an L1 cache layer for quick hits.
