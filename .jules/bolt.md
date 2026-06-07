## 2024-06-07 - ChromaDB Vector Search Bottleneck
**Learning:** The ChromaDB `TickerCache` operations (`search` and `store`) are synchronous and heavily I/O bound. Relying purely on the persistent vector cache for repeated queries creates a significant bottleneck (28s for 100 queries) even when offloaded to threads.
**Action:** Always complement persistent vector caches like ChromaDB with a thread-safe L1 in-memory LRU cache (`OrderedDict` with `threading.Lock()`) for frequent identical lookups, to drastically reduce I/O and executor overhead.
