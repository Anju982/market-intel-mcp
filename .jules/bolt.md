## 2024-05-18 - Pandas Iterrows Bottleneck
**Learning:** In the backend `get_historical_prices` function, looping through yfinance DataFrames using `.iterrows()` was a major bottleneck (O(N) row-by-row iteration doing manual conversions). Pandas is fundamentally not designed for fast manual iteration.
**Action:** Always replace `.iterrows()` in API endpoints with vectorized Pandas operations: flatten/reset index, format dates directly on columns (`dt.strftime`), and use `to_dict('records')` to instantly convert the DataFrame to a list of Python dictionaries. This yielded a ~59x speedup.
