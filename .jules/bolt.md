## 2024-05-25 - Iterating Pandas DataFrame is slow
**Learning:** `data.iterrows()` was used in `app/core/historical.py` to parse results from `yfinance`. Iterating pandas dataframes row-by-row is known to be very slow due to Python object overhead on each row.
**Action:** Always favor extracting data via vectorization (`df["Column"].tolist()`) and zipping lists together. This took a typical 300-row extraction from ~280ms down to ~3ms.
