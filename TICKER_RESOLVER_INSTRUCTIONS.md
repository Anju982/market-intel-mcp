# Ticker Resolver – Gemini Development Instructions
## Integriti Market Bot · `app/core/ticker_resolver.py`

> **Hand this file to Gemini CLI as the sole context for the task.**
> It contains everything needed: what exists, what to build, the exact contract, and test cases.

---

## 1. Project Context

You are working on **Integriti Market Bot**, a Discord/Telegram trading bot that
fetches live market prices. The entry point for all price queries is
`app/core/ticker_resolver.py`.

Users type things like `/price chainlink`, `/price TSM`, `/price natural gas`.
The resolver must convert any of these into three API-ready tickers:

| Field | Purpose | Example |
|-------|---------|---------|
| `yf` | yfinance ticker | `GC=F`, `LINK-USD`, `TSM` |
| `fh` | Finnhub symbol | `OANDA:XAU_USD`, `BINANCE:LINKUSDT`, `TSM` |
| `display` | Human-readable label shown in bot reply | `XAUUSD`, `LINKUSD`, `TSM` |

Both data sources are used because **Finnhub has better real-time data for
forex and crypto, but fails on indices and some commodities** — in those cases
the caller falls back to yfinance. The resolver must populate both fields
regardless.

---

## 2. Current File: What Already Exists

The file `app/core/ticker_resolver.py` has been redesigned and contains:

### `ALIAS_RULES` (dict)
~110 lowercase string keys → canonical KEY string.
Handles colloquial names: `"chainlink" → "LINK"`, `"natural gas" → "NATGAS"`, `"tsmc" → "TSM"`.

### `RESOLVED_TABLE` (dict)
Canonical KEY → `{display, yf, fh}` for instruments whose API tickers are
**non-obvious** (commodities, indices, forex, a few crypto edge cases).
Plain equities and most crypto are **not** in this table — they are derived dynamically.

### `KNOWN_CRYPTO_SYMS` (set)
~50 known crypto symbols for category detection.

### `_derive_tickers(symbol: str) → dict`
Programmatically constructs `yf`/`fh` from a symbol:
- In `RESOLVED_TABLE` → return that entry
- In `KNOWN_CRYPTO_SYMS` → `{sym}-USD` / `BINANCE:{sym}USDT`
- 6-char alphabetic → treat as forex pair → `{pair}=X` / `OANDA:{cur1}_{cur2}`
- Anything else → treat as equity, return symbol as-is for both

### `TickerResolver` (class)
Resolution pipeline:
1. Normalize input (lowercase, strip punctuation)
2. Check `ALIAS_RULES`
3. Check `RESOLVED_TABLE` direct key match
4. If input looks like a raw ticker symbol (`[A-Z0-9.\-]{1,10}`) → `_derive_tickers()` directly
5. Gemini LLM fallback for natural language names not matched above
6. Return failure with suggestions

The Gemini call in step 5 asks for `{symbol, category, confidence}` only —
**not** full API tickers, because Gemini is unreliable at knowing `GC=F` vs
`XAUUSD`. The code derives tickers itself after receiving the symbol.

---

## 3. The Problem Being Solved

**Before the redesign**, these all failed:

```
/price chainlink     → ❓ Could not resolve
/price polkadot      → ❓ Could not resolve
/price ada           → ❓ Could not resolve
/price dot           → ❓ Could not resolve
/price AMPL          → ❓ Could not resolve
/price tsmc          → ❓ Could not resolve
/price TSM           → ❓ Could not resolve
```

Root cause: Gemini correctly identified the symbol (e.g. `LINK`) but
`RESOLVED_TABLE` had no entry for it, so `_build_response` returned broken
tickers. The fix was `_derive_tickers()` + the dynamic symbol shortcut.

---

## 4. Your Task: Add ChromaDB Vector Cache Layer

### 4.1 Why

When Gemini resolves an unknown name (e.g. `/price ampleforth`), the result
is correct but costs an LLM API call every time.

A **ChromaDB vector cache** solves this:
- First resolution of `"ampleforth"` → Gemini → store embedding + result in Chroma
- Next time `"ampleforth"` (or `"ampl token"`, `"amp coin"`) comes in → vector
  similarity search returns the cached result instantly, no LLM call
- Over time the cache self-populates from real user queries
- Unknown/obscure instruments that Gemini resolves correctly are remembered permanently

### 4.2 What to Build

Create a new file: **`app/core/ticker_cache.py`**

Then modify **`app/core/ticker_resolver.py`** to call the cache as an
additional pipeline step.

---

## 5. Specification: `ticker_cache.py`

### Dependencies

```
chromadb>=0.5.0
```

Add to `requirements.txt`. Use the **embedded (local)** ChromaDB client —
no server required. Persist to `./data/ticker_cache/` by default (configurable
via env var `TICKER_CACHE_DIR`).

Use ChromaDB's **built-in embedding function** (default: `all-MiniLM-L6-v2`
via `chromadb.utils.embedding_functions.DefaultEmbeddingFunction`) so there
is no extra embedding API dependency.

### Class: `TickerCache`

```python
class TickerCache:
    def __init__(self, persist_dir: str = "./data/ticker_cache"):
        ...

    def search(self, query: str, threshold: float = 0.82) -> Optional[Dict[str, Any]]:
        """
        Embed `query` and search the collection.
        Return the best matching resolution dict if similarity >= threshold.
        Return None if no match above threshold.

        The returned dict has the same shape as TickerResolver.resolve():
          {key, display, yf, fh, confidence, matched_via}
        where matched_via = "vector_cache".
        """

    def store(self, query: str, resolution: Dict[str, Any]) -> None:
        """
        Store a successful resolution in the cache.
        Document = the original query string.
        Metadata = the full resolution dict (key, display, yf, fh, confidence).
        ID = sha256(query.lower().strip())[:16]  — deduplicate on exact query.

        Only store if confidence != "none" and key is not None.
        Do NOT store results from matched_via="failed".
        """

    def invalidate(self, key: str) -> int:
        """
        Delete all cached entries where metadata.key == `key`.
        Returns count of deleted entries.
        Useful when a ticker mapping is known to be wrong.
        """

    def stats(self) -> Dict[str, Any]:
        """
        Return {"total_entries": int, "collection_name": str, "persist_dir": str}
        """
```

### Collection Schema

```
collection name : "ticker_resolutions"
document        : original user query string  (e.g. "ampleforth")
metadata keys   : key, display, yf, fh, confidence, matched_via, stored_at (ISO timestamp)
id              : sha256(query.lower().strip())[:16]
```

### Threshold Guidance

| Threshold | Behaviour |
|-----------|-----------|
| `< 0.75` | Too loose — unrelated instruments may match |
| `0.82` | **Recommended default** — catches typos and paraphrases |
| `> 0.92` | Near-exact only — safe for high-stakes use |

Expose threshold as a parameter so callers can tighten it for ambiguous
asset classes (e.g. forex pairs where `EURUSD` and `GBPUSD` are close in
embedding space).

---

## 6. Specification: Modifications to `ticker_resolver.py`

### 6.1 Updated Pipeline

Insert the cache as **Step 3** (before the dynamic symbol shortcut):

```
1. Normalize input
2. ALIAS_RULES exact match          → return (high confidence)
3. RESOLVED_TABLE exact key match   → return (high confidence)
4. [NEW] Vector cache search        → return if hit (cached confidence)
5. Dynamic symbol shortcut          → return (medium confidence)
6. Gemini LLM                       → store result in cache → return
7. Failure
```

### 6.2 Cache Integration in `TickerResolver`

```python
# In __init__:
from app.core.ticker_cache import TickerCache
self.cache = TickerCache()

# In resolve(), after RESOLVED_TABLE check, before dynamic symbol:
cached = self.cache.search(normalized)
if cached:
    return cached

# After successful Gemini resolution:
self.cache.store(user_input, result)
return result
```

### 6.3 Also cache dynamic symbol hits (optional but recommended)

After Step 5 (dynamic symbol), call `self.cache.store(user_input, result)`
so that even short-form symbols get cached. This means the second lookup
for `"TSM"` returns from vector cache (Step 4) without regex evaluation.

### 6.4 Public method: `invalidate_cache(key: str)`

Add to `TickerResolver`:

```python
def invalidate_cache(self, key: str) -> int:
    """Remove all cache entries for a canonical key. Returns count deleted."""
    return self.cache.invalidate(key)
```

---

## 7. Specification: `TickerCacheAdmin` CLI (optional, low-priority)

Create a minimal CLI script at `scripts/cache_admin.py` for ops use:

```bash
python scripts/cache_admin.py stats
python scripts/cache_admin.py search "ampleforth"
python scripts/cache_admin.py invalidate AMPL
python scripts/cache_admin.py export cache_export.json
python scripts/cache_admin.py import cache_export.json
```

The `export` command dumps all documents + metadata as a JSON array.
The `import` command bulk-loads from that JSON (used for seeding a fresh
instance from a known-good cache export).

---

## 8. Exact Return Contract

Every path in `resolve()` must return a dict with exactly these keys:

```python
{
    "key":        str | None,   # canonical symbol e.g. "LINK", "GOLD", "TSM"
    "display":    str | None,   # label for bot output e.g. "LINKUSD", "XAUUSD"
    "yf":         str | None,   # yfinance ticker e.g. "LINK-USD", "GC=F", "TSM"
    "fh":         str | None,   # Finnhub symbol e.g. "BINANCE:LINKUSDT", "TSM"
    "confidence": str,          # "high" | "medium" | "low" | "none"
    "matched_via": str,         # see table below
}
```

`matched_via` values:

| Value | Set by |
|-------|--------|
| `"alias"` | ALIAS_RULES match |
| `"exact_table"` | RESOLVED_TABLE match |
| `"vector_cache"` | ChromaDB hit |
| `"dynamic_symbol"` | `_derive_tickers()` shortcut |
| `"gemini_llm"` | Gemini API call |
| `"failed"` | Nothing worked (key/display/yf/fh all None) |

Failure responses also include:
```python
"suggestion": "Try a known symbol (e.g. BTC, AAPL, GOLD) or a full name (e.g. 'chainlink')."
```

---

## 9. Test Cases

After implementation, all of the following must resolve without error.
Write these as `pytest` tests in `tests/test_ticker_resolver.py`.

### 9.1 Must resolve via ALIAS_RULES (matched_via = "alias")

| Input | Expected key | Expected yf |
|-------|-------------|-------------|
| `chainlink` | `LINK` | `LINK-USD` |
| `polkadot` | `DOT` | `DOT-USD` |
| `cardano` | `ADA` | `ADA-USD` |
| `natural gas` | `NATGAS` | `NG=F` |
| `tsmc` | `TSM` | `TSM` |
| `saudi aramco` | `2222.SR` | `2222.SR` |
| `ampleforth` | `AMPL` | `AMPL-USD` |
| `gold` | `GOLD` | `GC=F` |
| `s&p 500` | `SPX` | `^GSPC` |

### 9.2 Must resolve via dynamic symbol shortcut (matched_via = "dynamic_symbol")

| Input | Expected key | Expected yf |
|-------|-------------|-------------|
| `TSM` | `TSM` | `TSM` |
| `AMPL` | `AMPL` | `AMPL-USD` |
| `DOT` | `DOT` | `DOT-USD` |
| `ADA` | `ADA` | `ADA-USD` |
| `2222.SR` | `2222.SR` | `2222.SR` |

### 9.3 Vector cache round-trip

```python
async def test_vector_cache_round_trip():
    resolver = TickerResolver()
    # First call — goes to Gemini or dynamic
    r1 = await resolver.resolve("ampleforth token")
    assert r1["key"] is not None

    # Second call — must come from cache
    r2 = await resolver.resolve("ampleforth token")
    assert r2["matched_via"] == "vector_cache"
    assert r2["key"] == r1["key"]
```

### 9.4 Fuzzy cache hit (semantically similar query)

```python
async def test_vector_cache_fuzzy():
    resolver = TickerResolver()
    await resolver.resolve("chainlink crypto")   # seeds cache via Gemini
    r = await resolver.resolve("chain link coin") # should hit cache
    assert r["key"] == "LINK"
    assert r["matched_via"] == "vector_cache"
```

### 9.5 Invalidation

```python
def test_invalidate():
    cache = TickerCache()
    cache.store("ampleforth", {"key": "AMPL", "display": "AMPLUSD",
                               "yf": "AMPL-USD", "fh": "BINANCE:AMPLUSDT",
                               "confidence": "high", "matched_via": "alias"})
    deleted = cache.invalidate("AMPL")
    assert deleted >= 1
    result = cache.search("ampleforth")
    assert result is None
```

---

## 10. File & Directory Layout

```
app/
  core/
    ticker_resolver.py     ← modify (add cache integration)
    ticker_cache.py        ← create (new)
data/
  ticker_cache/            ← auto-created by ChromaDB on first run
scripts/
  cache_admin.py           ← create (optional CLI)
tests/
  test_ticker_resolver.py  ← create / extend
requirements.txt           ← add chromadb>=0.5.0
```

---

## 11. Implementation Constraints & Notes

1. **ChromaDB must be embedded (local), not server mode.** No Docker, no
   network dependency. Use `chromadb.PersistentClient(path=persist_dir)`.

2. **Do not use OpenAI embeddings.** Use ChromaDB's default embedding function
   (`chromadb.utils.embedding_functions.DefaultEmbeddingFunction()`). It runs
   locally via `onnxruntime` with no API key.

3. **The cache must be async-safe.** ChromaDB's Python client is synchronous.
   Wrap all cache calls in `asyncio.to_thread()` inside `TickerResolver.resolve()`
   — the same pattern already used for the Gemini call.

4. **Graceful degradation.** If ChromaDB import fails or the collection is
   corrupt, log a warning and skip the cache layer entirely — do not crash
   the resolver. The pipeline continues to Step 5 (dynamic symbol).

5. **`_derive_tickers()` is the single source of truth** for yf/fh format.
   Never hardcode `"{sym}-USD"` or `"BINANCE:{sym}USDT"` outside that function.
   The cache stores the *derived output*, not the raw symbol, so it must be
   populated after `_derive_tickers()` is called.

6. **Do not call Gemini for inputs that match Step 4 (dynamic symbol).**
   The dynamic shortcut exists precisely to avoid LLM cost for obvious tickers.
   The cache call (Step 3) runs before the dynamic shortcut — a cache hit on
   `"TSM"` is fine, but if there's no cache hit, Step 5 handles it without
   Gemini.

7. **Threshold for forex pairs should be higher** (≥ 0.90) because `"euro"`
   and `"pound"` are semantically close and a mis-hit here would return the
   wrong pair. Either pass the tighter threshold from the resolver for forex-
   category results, or document that the admin can tune this.

8. **Thread safety for the singleton.** `get_ticker_resolver()` uses a global
   `_resolver`. If the bot runs in an async loop, this is fine. Do not add
   thread locks unless a multi-threaded use case is introduced.

---

## 12. Quick-Start for Gemini CLI

Run in this order:

```bash
# 1. Install new dependency
pip install "chromadb>=0.5.0"

# 2. Create the cache module
# → write app/core/ticker_cache.py per spec in section 5

# 3. Modify the resolver
# → apply changes from section 6 to app/core/ticker_resolver.py

# 4. Run tests
pytest tests/test_ticker_resolver.py -v

# 5. Smoke-test the previously-failing inputs
python - <<'EOF'
import asyncio
from app.core.ticker_resolver import get_ticker_resolver

cases = [
    "chainlink", "polkadot", "ada", "dot",
    "AMPL", "saudiarmaco", "tsmc", "TSM",
]

async def main():
    r = get_ticker_resolver()
    for c in cases:
        result = await r.resolve(c)
        status = "✅" if result["key"] else "❌"
        print(f"{status} {c:20s} → key={result['key']:10s}  yf={result['yf']:15s}  via={result['matched_via']}")

asyncio.run(main())
EOF
```

Expected output:
```
✅ chainlink            → key=LINK        yf=LINK-USD       via=alias
✅ polkadot             → key=DOT         yf=DOT-USD        via=alias
✅ ada                  → key=ADA         yf=ADA-USD        via=alias
✅ dot                  → key=DOT         yf=DOT-USD        via=alias
✅ AMPL                 → key=AMPL        yf=AMPL-USD       via=dynamic_symbol
✅ saudiarmaco          → key=2222.SR     yf=2222.SR        via=alias
✅ tsmc                 → key=TSM         yf=TSM            via=alias
✅ TSM                  → key=TSM         yf=TSM            via=dynamic_symbol
```

---

## 13. Future Enhancements (Do Not Implement Now)

These are documented for planning purposes only. Do not build these in the
current task — they are listed so Gemini does not spontaneously add them.

- **Scheduled cache warming**: a background job that pre-resolves the top-N
  queried symbols from bot logs and seeds the cache on startup.
- **Cache hit analytics**: count how many requests are served from cache vs
  LLM; surface this in `/admin stats`.
- **Multi-language aliases**: non-English instrument names (e.g. `"金" → GOLD`,
  `"石油" → CRUDE`). ChromaDB's multilingual embedding model
  (`paraphrase-multilingual-MiniLM-L12-v2`) supports this as a drop-in swap.
- **Confidence decay**: reduce stored confidence over time for volatile
  instruments (e.g. meme coins that change exchange listings).
- **Shared remote cache**: replace local ChromaDB with a shared instance
  (e.g. Chroma Cloud or Qdrant) for multi-instance bot deployments.
