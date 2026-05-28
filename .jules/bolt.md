## 2024-05-24 - [LRU Cache for Vector DB Backed Resolvers]
**Learning:** The `TickerResolver` uses ChromaDB as a vector cache for fuzzy matching. However, hitting the vector DB on every resolve call—even for identical, static symbols—adds massive overhead (up to ~350ms per call) because ChromaDB operations require I/O.
**Action:** Always implement a fast, in-memory L1 cache (like `OrderedDict` for LRU capabilities) to handle exact duplicate lookups before falling back to the L2 vector database. This reduces lookup time for repeated tokens from hundreds of milliseconds to under a microsecond.
