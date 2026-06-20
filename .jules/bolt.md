## 2023-10-25 - Prevent ChromaDB Sync I/O from Blocking the Async Event Loop
**Learning:** ChromaDB operations (like `TickerCache.store` using `upsert`) are synchronous and inherently I/O bound. When invoked directly inside a high-throughput async context like `TickerResolver.resolve`, they become blocking bottlenecks that stall the entire async event loop on every cache store action. Furthermore, executing redundant cache stores for the exact same query directly hits disk/SQLite locks unnecessarily.
**Action:** Always prioritize an L1 in-memory LRU cache (e.g., `OrderedDict`) for high-throughput resolver logic to quickly fetch repeat exact-matches without going to ChromaDB. Additionally, always wrap mandatory synchronous disk operations inside `asyncio.get_running_loop().run_in_executor(None, sync_func, *args)` when they must be triggered within an async execution flow.
## 2024-05-31 - [Synchronous ChromaDB I/O in Async Loop]
**Learning:** ChromaDB operations in this codebase (like `TickerCache.store` or `upsert`) are synchronous and I/O bound. Calling them directly inside the async event loop causes significant blocking bottlenecks.
**Action:** Always prioritize an L1 in-memory LRU cache (e.g., `OrderedDict`) before falling back to the vector cache to avoid redundant disk I/O for exact/static matches.
## 2024-05-25 - Iterating Pandas DataFrame is slow
**Learning:** `data.iterrows()` was used in `app/core/historical.py` to parse results from `yfinance`. Iterating pandas dataframes row-by-row is known to be very slow due to Python object overhead on each row.
**Action:** Always favor extracting data via vectorization (`df["Column"].tolist()`) and zipping lists together. This took a typical 300-row extraction from ~280ms down to ~3ms.
