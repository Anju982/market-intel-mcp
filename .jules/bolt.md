## 2024-05-31 - [Synchronous ChromaDB I/O in Async Loop]
**Learning:** ChromaDB operations in this codebase (like `TickerCache.store` or `upsert`) are synchronous and I/O bound. Calling them directly inside the async event loop causes significant blocking bottlenecks.
**Action:** Always prioritize an L1 in-memory LRU cache (e.g., `OrderedDict`) before falling back to the vector cache to avoid redundant disk I/O for exact/static matches.
## 2024-05-25 - Iterating Pandas DataFrame is slow
**Learning:** `data.iterrows()` was used in `app/core/historical.py` to parse results from `yfinance`. Iterating pandas dataframes row-by-row is known to be very slow due to Python object overhead on each row.
**Action:** Always favor extracting data via vectorization (`df["Column"].tolist()`) and zipping lists together. This took a typical 300-row extraction from ~280ms down to ~3ms.
