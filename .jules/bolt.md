## 2024-06-19 - Concurrent cache locks

**Learning:** When using both an in-memory L1 cache and a persistent L2 cache (ChromaDB), using a single lock for both fast in-memory operations and slow database I/O creates a significant bottleneck. Fast L1 reads get blocked waiting for background L2 writes to complete.

**Action:** Always use separate locks (`_l1_lock` and `_l2_lock`) when mixing fast synchronous state with slow I/O bound state to maximize concurrency.
## 2024-05-24 - [Thread Pool and Locks for ChromaDB Vector Cache]
**Learning:** Offloading synchronous ChromaDB writes safely without blocking event loops is not only about using asynchronous functions; it requires managed thread pooling and strict SQLite concurrency locks to avoid "database is locked" errors and race conditions in concurrent reads/writes from L1 caching.
**Action:** Always implement L1 caching when accessing slower disk-based L2 DBs like ChromaDB. Ensure un-thread-safe data structures like OrderedDict use explicit threading locks, and use a ThreadPoolExecutor for offloaded queries rather than naked asyncio.run_in_executor where thread pooling sizes cannot be easily controlled locally.
## 2024-05-30 - ChromaDB Synchronous I/O Blocking Async Loop

**Learning:** ChromaDB operations (`query`, `upsert`, `delete`) in `app/core/ticker_cache.py` are synchronous and I/O bound. Even when called from within the async methods of `TickerResolver`, these operations block the main async event loop. Furthermore, directly offloading everything to threads without thread pool management can lead to thread exhaustion, and concurrent SQLite access without proper locking can cause `database is locked` errors. `OrderedDict` is not thread-safe.

**Action:**
1. Always prioritize an L1 in-memory fast cache (like `OrderedDict`) for O(1) lookups to avoid hitting ChromaDB entirely for hot queries.
2. Ensure shared in-memory data structures (like the L1 `OrderedDict`) are protected with `threading.Lock()` when accessed by both the main thread and background threads.
3. Offload blocking background writes to a managed thread pool (e.g., `ThreadPoolExecutor`) rather than unmanaged threads.
4. Protect ChromaDB API calls with a dedicated `threading.Lock()` to serialize SQLite access and prevent DB locks.
5. Ensure L2 cache hits are promoted back to L1.
## 2024-06-16 - Synchronous ChromaDB Upserts Blocking Async Event Loop
**Learning:** ChromaDB store/upsert operations are blocking I/O calls. Calling them synchronously within an async path (like `TickerCache.store` from `TickerResolver.resolve`) blocks the main event loop and degrades performance. Using thread pools requires careful locking because shared memory elements (like `OrderedDict` or ChromaDB clients) are not inherently thread-safe and can encounter "database is locked" SQLite exceptions.
**Action:** Implemented a two-tier caching strategy. I offloaded blocking L2 (ChromaDB) disk writes to an isolated `ThreadPoolExecutor(max_workers=2)`, and protected the shared thread resources with explicit `threading.Lock()` instances to protect an L1 fast-access `OrderedDict` cache.
## 2024-06-15 - ChromaDB synchronous I/O blocking the async loop
**Learning:** ChromaDB operations (`search`, `store`, `upsert`) are synchronous and heavily I/O bound. When invoked directly inside the `asyncio` event loop (e.g., during ticker resolution caching), they block the main thread, causing significant performance bottlenecks and increasing latency on hot paths.
**Action:** Always implement an in-memory L1 cache (e.g., `OrderedDict`) for hot paths and offload L2 (ChromaDB) mutations/upserts to a managed background thread pool (`ThreadPoolExecutor`). Protect shared L1 cache objects with `threading.Lock()` to ensure thread safety when using `OrderedDict`. Protect ChromaDB access with a dedicated lock to avoid SQLite 'database is locked' errors.
## 2024-06-14 - TickerCache offload blocks async loop
**Learning:** ChromaDB operations in this codebase (like `TickerCache.store` or `upsert`) are synchronous and I/O bound. Calling them directly inside the async event loop without `asyncio.to_thread` or an executor causes significant blocking bottlenecks. In `app/core/ticker_cache.py`, the cache is accessed synchronously by other parts of the application.
**Action:** When implementing L1 caches over ChromaDB, prioritize fast L1 in-memory LRU caches (`OrderedDict`). When offloading blocking writes to `ThreadPoolExecutor` (or similar tools) to protect the main flow, ensure shared in-memory structures are protected with `threading.Lock()` because `OrderedDict` is not thread-safe. Furthermore, to prevent SQLite 'database is locked' errors with ChromaDB, also wrap database writes and reads with a dedicated lock. Ensure L2 search hits are promoted back to L1.
## 2025-06-13 - Sync operations blocking the event loop in TickerCache
**Learning:** ChromaDB operations in this codebase (like `TickerCache.store` or `upsert`) are synchronous and I/O bound. Calling them directly inside the async event loop causes significant blocking bottlenecks.
**Action:** When offloading blocking operations to `asyncio.to_thread` or `loop.run_in_executor` to protect the async event loop, ensure shared in-memory structures are protected with `threading.Lock()` because `OrderedDict` is not thread-safe. Add an L1 in-memory cache to reduce the number of slow L2 vector database queries.
## 2024-05-19 - Synchronous ChromaDB blocks the async event loop

**Learning:** ChromaDB operations in this codebase (like `TickerCache.store` or `upsert`) are synchronous and I/O bound. Calling them directly inside the async event loop causes significant blocking bottlenecks. In addition, calling `asyncio.to_thread` or running ChromaDB off the main thread can lead to SQLite "database is locked" errors during concurrent operations.
**Action:** Always wrap `chromadb.PersistentClient` operations in `threading.Lock()` when accessing from multiple threads to prevent SQLite deadlocks. Implement an in-memory L1 cache (`OrderedDict`) to instantly resolve hits and offload the L2 ChromaDB storage to background threads using `threading.Thread(target=...)`. Since `OrderedDict` is also not thread-safe, wrap it in its own `threading.Lock()` as well. Ensure L2 search hits are promoted back up to L1 to maximize speed on subsequent hits.
## 2024-06-11 - Offloading ChromaDB and using L1 cache in TickerCache
**Learning:** ChromaDB operations (like `search` and `store`) in this codebase are synchronous and I/O bound. Calling them directly inside the async event loop causes significant blocking bottlenecks. Also, offloading blocking operations to `asyncio.get_running_loop().run_in_executor` requires that shared in-memory structures (like `OrderedDict` for LRU cache) be protected with `threading.Lock()` because they are not thread-safe. Furthermore, concurrent access to ChromaDB can cause SQLite 'database is locked' errors, so a dedicated DB lock is needed.
**Action:** When implementing caches over ChromaDB or offloading blocking tasks, always use an L1 in-memory LRU cache (e.g. `OrderedDict`) for speed, protect it with a lock, and protect the ChromaDB operations with a separate lock. Ensure L2 search hits are promoted back to L1, and always use `run_in_executor` to keep the async event loop free.
## 2024-06-10 - ChromaDB sync bottleneck

**Learning:** ChromaDB operations in this codebase are synchronous and I/O bound. Calling them directly (or even inside `run_in_executor`) for cache lookups causes significant blocking bottlenecks in an async event loop environment, slowing down the system dramatically under load.

**Action:** Added an `OrderedDict` L1 in-memory cache wrapped with `threading.Lock()` to intercept lookups immediately without disk I/O. Future optimizations offloading to threads should remember to protect shared memory with threading locks.
## 2024-05-18 - TickerResolver ChromaDB Sync Blocking Bottleneck
**Learning:** The ChromaDB operations used for caching ticker resolutions (via `TickerCache.store` and `search`) are synchronous and I/O-bound. Calling them directly inside the async event loop of `TickerResolver.resolve` creates significant blocking bottlenecks, particularly for high-throughput, concurrent requests typical in the app. Using L1 in-memory caches (like `OrderedDict`) provides massive speedups for frequent accesses.
**Action:** Always prioritize thread-safe L1 memory caches (using `threading.Lock` to protect `OrderedDict`) for frequently requested data before hitting an external/disk-based store. Offload all blocking synchronous I/O operations (like ChromaDB `store`/`search` writes) to a background thread pool using `asyncio.get_running_loop().run_in_executor()` to preserve the async event loop's responsiveness.
## 2025-02-23 - ChromaDB operations block the async event loop

**Learning:** ChromaDB operations in this codebase (like `TickerCache.store` or `upsert`) are synchronous and I/O bound. Calling them directly inside the async event loop (like in `TickerResolver.resolve`) causes significant blocking bottlenecks.

**Action:** Prioritize L1 in-memory LRU caches (e.g., `OrderedDict`). When offloading blocking operations to `asyncio.to_thread` or `loop.run_in_executor` to protect the async event loop, ensure shared in-memory structures are protected with `threading.Lock()` because `OrderedDict` is not thread-safe.
## 2024-06-07 - ChromaDB Vector Search Bottleneck
**Learning:** The ChromaDB `TickerCache` operations (`search` and `store`) are synchronous and heavily I/O bound. Relying purely on the persistent vector cache for repeated queries creates a significant bottleneck (28s for 100 queries) even when offloaded to threads.
**Action:** Always complement persistent vector caches like ChromaDB with a thread-safe L1 in-memory LRU cache (`OrderedDict` with `threading.Lock()`) for frequent identical lookups, to drastically reduce I/O and executor overhead.
## 2024-05-24 - Thread-safe LRU Cache for Synchronous ChromaDB Bottleneck
**Learning:** ChromaDB operations (`query`, `upsert`) are synchronous I/O. Calling them inside async contexts without offloading blocks the event loop. Even with `loop.run_in_executor()`, repeated resolutions hit ChromaDB. Adding an L1 in-memory cache drastically reduces disk/db operations, but standard `OrderedDict` is not thread-safe when mutated concurrently from executor threads.
**Action:** When creating in-memory caches to sit in front of blocking IO handled by `run_in_executor`, always protect the shared L1 structure (`OrderedDict`) with `threading.Lock()`. Furthermore, all synchronous DB writes within `async` functions must be explicitly offloaded via `asyncio.to_thread` or `run_in_executor`.
## 2024-05-18 - Avoid Blocking the Async Event Loop with I/O Cache
**Learning:** Calling ChromaDB's `upsert` in `TickerCache.store` or `TickerCache.search` directly inside an async event loop causes massive blocking bottlenecks. Since `yfinance` caching uses these methods, we need to offload them and add L1 cache. However, `OrderedDict` is not thread-safe.
**Action:** When creating in-memory L1 caches or offloading blocking file operations, ensure thread-safe implementation like using a `threading.Lock()` alongside `asyncio.to_thread` for the heavier vector DB stores.
## 2024-05-24 - ChromaDB sync blocking in async loop
**Learning:** ChromaDB operations are synchronous and I/O bound. Calling them directly in an async event loop causes bottlenecks. Using L1 in-memory caches like OrderedDict is beneficial but they aren't thread-safe.
**Action:** Offload blocking DB ops to loop.run_in_executor and protect shared L1 memory with threading.Lock().
## 2024-06-02 - Synchronous ChromaDB blocks the async event loop
**Learning:** The ChromaDB vector database is not asynchronous natively. Synchronous `store` and `search` operations from ChromaDB were executed directly in the event loop, causing serious application blocking.
**Action:** When ChromaDB interactions like `.store` or `.search` are triggered during asynchronous processes, they must be wrapped in `loop.run_in_executor`. Also, implement in-memory `OrderedDict` caches (with `threading.Lock()` to protect thread safety during the offloaded tasks) as an L1 cache layer for quick hits.
## 2024-05-18 - TickerCache ChromaDB Synchronous Bottleneck
**Learning:** ChromaDB operations in this codebase (`TickerCache.store` and `search`) are synchronous and I/O bound. Calling them directly inside the async event loop (like in `TickerResolver.resolve`) causes significant blocking bottlenecks, degrading overall application responsiveness.
**Action:** Always offload synchronous blocking I/O (like ChromaDB operations) to `loop.run_in_executor` in async contexts. Add thread-safe L1 caches (e.g. `OrderedDict` with `threading.Lock()`) to mitigate slow fallback calls, ensuring shared structures are protected since `OrderedDict` is not inherently thread-safe.
## 2023-10-25 - Prevent ChromaDB Sync I/O from Blocking the Async Event Loop
**Learning:** ChromaDB operations (like `TickerCache.store` using `upsert`) are synchronous and inherently I/O bound. When invoked directly inside a high-throughput async context like `TickerResolver.resolve`, they become blocking bottlenecks that stall the entire async event loop on every cache store action. Furthermore, executing redundant cache stores for the exact same query directly hits disk/SQLite locks unnecessarily.
**Action:** Always prioritize an L1 in-memory LRU cache (e.g., `OrderedDict`) for high-throughput resolver logic to quickly fetch repeat exact-matches without going to ChromaDB. Additionally, always wrap mandatory synchronous disk operations inside `asyncio.get_running_loop().run_in_executor(None, sync_func, *args)` when they must be triggered within an async execution flow.
## 2024-05-31 - [Synchronous ChromaDB I/O in Async Loop]
**Learning:** ChromaDB operations in this codebase (like `TickerCache.store` or `upsert`) are synchronous and I/O bound. Calling them directly inside the async event loop causes significant blocking bottlenecks.
**Action:** Always prioritize an L1 in-memory LRU cache (e.g., `OrderedDict`) before falling back to the vector cache to avoid redundant disk I/O for exact/static matches.
## 2024-05-25 - Iterating Pandas DataFrame is slow
**Learning:** `data.iterrows()` was used in `app/core/historical.py` to parse results from `yfinance`. Iterating pandas dataframes row-by-row is known to be very slow due to Python object overhead on each row.
**Action:** Always favor extracting data via vectorization (`df["Column"].tolist()`) and zipping lists together. This took a typical 300-row extraction from ~280ms down to ~3ms.
## 2025-06-23 - Reuse redundant DataFrame operations
**Learning:** Re-calculating identical Pandas rolling operations (like `df['price'].rolling(window=20).mean()` for SMA_20 and then later for BB_Mid) causes unnecessary and slow redundant computation overhead.
**Action:** Always assign and reuse pre-calculated columns when multiple technical indicators rely on the exact same base metric (like SMA). This prevents doubling the execution time of expensive dataframe rolling aggregations.
## 2025-06-23 - Optimize DataFrame lookups and rolling objects in technical indicators
**Learning:** Re-evaluating `df['price']` repeatedly and re-creating `rolling(window=20)` multiple times inside the technical indicators calculation causes redundant dataframe lookups and windowing operations, taking ~0.81ms. Using vectorized methods like `.clip()` instead of `.where()` for RSI simplifies logic and improves correctness on the first row while giving a slight speedup.
**Action:** Extract frequently used columns to local variables (`price = df['price']`). Cache the `rolling()` window object (`rolling_20 = price.rolling(window=20)`) and reuse it for both mean (SMA) and standard deviation (Bollinger Bands). This takes execution to ~0.79ms (a 2.5% performance increase) and fixes a subtle bug on first-row NaN handling for RSI.
## 2026-07-20 - [Asyncio Gather Bottleneck]
**Learning:** Sequential await calls (e.g. `await asyncio.gather(sentiment_task, category_task)` inside a loop) cause I/O bound bottlenecks by failing to parallelize independent NLP requests maximally. Grouping these independent tasks across loop iterations into a single list and executing them via one `asyncio.gather(*tasks)` dramatically improves speed.
**Action:** Always batch I/O bound async requests (such as remote API calls via huggingface hub) across all items in a batch into a single `asyncio.gather` list to maximize concurrency rather than awaiting them item-by-item in a loop.

## 2024-07-19 - Batching Async Tasks
**Learning:** Awaiting multiple IO-bound async tasks (like HF NLP calls) inside a loop sequentially creates a major bottleneck, essentially treating async tasks as synchronous calls.
**Action:** Always append async tasks to a list and use `await asyncio.gather(*tasks)` outside the loop to execute them concurrently. This cut execution time by a third (from 0.3s to 0.1s for 3 tasks).

## 2024-07-19 - Temporary Files
**Learning:** Temporary files created for profiling (e.g. `run_benchmark.py`) can accidentally be committed, polluting the repository.
**Action:** Always ensure temporary profiling scripts and benchmark files are removed from the filesystem before submitting the code.
## 2025-06-25 - Asyncio gather over sequential iteration

**Learning:** When multiple async tasks (like `get_sentiment` and `categorize_news` for multiple items) can be executed concurrently without depending on each other, iterating and awaiting them sequentially using `for item in items: await gather(...)` leaves significant performance on the table. In `app/core/intelligence.py`, fetching NLP tags for 3 news signals sequentially was bottlenecking the resolution pipeline.

**Action:** Accumulate all independent tasks into a single flat list and use a single `await asyncio.gather(*tasks)` to execute everything simultaneously, minimizing total latency overhead.
## 2025-06-25 - [Asyncio Gather for Concurrent NLP Tasks]
**Learning:** In `MarketIntelligence.synthesize_market_view`, multiple sequential loops calling `await asyncio.gather` internally (for sentiment and categorization of individual signals) created a bottleneck.
**Action:** Always batch all independent awaitables for a given sequence into a single list and execute them concurrently via a single `asyncio.gather(*tasks)` to maximize throughput and minimize latency.
## 2025-06-24 - Avoid redundant Pandas Series multiplications
**Learning:** Performing `bb_std * 2` twice sequentially in Bollinger Band calculations generates redundant O(N) array multiplications.
**Action:** Pre-compute reusable arithmetic operations on Pandas series (e.g., `bb_std_2 = bb_std * 2`) before using them in multiple subsequent calculations to reduce overhead without altering mathematical equivalence.
## 2025-06-24 - Double check DataFrame lookups and rolling objects optimizations
**Learning:** Re-evaluating `df['price']` repeatedly inside the technical indicators calculation causes redundant dataframe lookups. The `price` column extraction logic was previously broken, resulting in undefined variable errors. When updating such code, ensure the extraction properly assigns `price = df['price']` before using `price`.
**Action:** When implementing dataframe optimizations like extracting a column into a local variable (`price = df['price']`), ensure the assignment is complete and tested to avoid regressions.
## 2024-07-09 - Remove duplicate ChromaDB writes
**Learning:** In `TickerResolver`, `_store_result` already offloads ChromaDB stores to an executor thread. Redundant `loop.run_in_executor(None, self.cache.store, ...)` calls in the resolution logic were causing duplicate, blocking DB writes.
**Action:** When debugging duplicate or slow ChromaDB operations, check if utility methods like `_store_result` already handle offloading before repeating `run_in_executor` in the caller.
## 2023-10-27 - [Pandas where vs clip Performance]
**Learning:** Replacing `.where()` with `.clip()` for condition-based zeroing (e.g., in RSI calculations) followed by `.fillna()` is generally faster in pandas due to underlying C/Cython optimizations in `.clip()`, bypassing the need to create the intermediate boolean mask required by `.where()`.
**Action:** When calculating RSI or zeroing out negative/positive deltas, prefer `.clip(lower=0).fillna(0)` over `.where(delta > 0, 0)` to maximize pandas calculation speed.
