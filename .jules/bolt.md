## 2023-10-27 - [Pandas where vs clip Performance]
**Learning:** Replacing `.where()` with `.clip()` for condition-based zeroing (e.g., in RSI calculations) followed by `.fillna()` is generally faster in pandas due to underlying C/Cython optimizations in `.clip()`, bypassing the need to create the intermediate boolean mask required by `.where()`.
**Action:** When calculating RSI or zeroing out negative/positive deltas, prefer `.clip(lower=0).fillna(0)` over `.where(delta > 0, 0)` to maximize pandas calculation speed.
