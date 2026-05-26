import yfinance as yf
import pandas as pd
from datetime import datetime
from typing import List, Dict, Optional

# Mapping from internal/Finnhub symbols to Yahoo Finance tickers.
# NB: Yahoo-only symbols (those without OANDA: or BINANCE: prefix in config.py)
#     map directly to themselves, but we list them here explicitly for clarity.
YFINANCE_TICKERS: Dict[str, str] = {
    # Precious metals & base metals
    "OANDA:XAU_USD":    "GC=F",      # Gold
    "OANDA:XAG_USD":    "SI=F",      # Silver
    "OANDA:XCU_USD":    "HG=F",      # Copper
    "OANDA:XPT_USD":    "PL=F",      # Platinum
    "OANDA:XPD_USD":    "PA=F",      # Palladium
    # Energy
    "OANDA:BCO_USD":    "BZ=F",      # Brent Crude
    "OANDA:WTICO_USD":  "CL=F",      # WTI Crude
    "OANDA:NATGAS_USD": "NG=F",      # Natural Gas
    # Agriculture
    "OANDA:WHEAT_USD":  "ZW=F",      # Wheat
    "OANDA:CORN_USD":   "ZC=F",      # Corn
    "OANDA:SOYBN_USD":  "ZS=F",      # Soybeans
    "OANDA:SUGAR_USD":  "SB=F",      # Sugar
    # Bonds
    "OANDA:USB10Y_USD": "^TNX",      # US 10Y
    "OANDA:USB30Y_USD": "^TYX",      # US 30Y
    # Indices
    "OANDA:US30_USD":   "^DJI",      # Dow Jones
    "OANDA:NAS100_USD": "^IXIC",     # Nasdaq
    "OANDA:SPX500_USD": "^GSPC",     # S&P 500
    "OANDA:DE30_EUR":   "^GDAXI",    # DAX
    "OANDA:UK100_GBP":  "^FTSE",     # FTSE 100
    # Asian indices
    "OANDA:JP225_USD":  "^N225",     # Nikkei 225
    "OANDA:KR200_USD":  "^KS11",     # KOSPI
    "OANDA:HK33_HKD":   "^HSI",      # Hang Seng
    "OANDA:CN50_USD":   "000001.SS", # Shanghai Composite
    # Risk factors
    "OANDA:VIX_USD":    "^VIX",      # VIX
    "OANDA:USDOLLAR":   "DX=F",      # US Dollar Index
    # Crypto
    "BINANCE:BTCUSDT":  "BTC-USD",
    "BINANCE:ETHUSDT":  "ETH-USD",
    "BINANCE:SOLUSDT":  "SOL-USD",
    # Yahoo-polled only
    "^NSEI":            "^NSEI",     # Nifty 50 (moved from OANDA:IN50_USD)
    "^BSESN":           "^BSESN",   # BSE Sensex
    "LNG":               "LNG",       # LNG proxy (Cheniere Energy); JKM=F is delisted
    "LIT":              "LIT",      # Lithium & Cobalt ETF
    "VLO":              "VLO",      # Bitumen proxy (Valero Energy)
    "EPD":              "EPD",      # Propane & Butane proxy (Enterprise Products)
    "BTU":              "BTU",      # Coal proxy (Peabody Energy)
    "DC=F":             "DC=F",     # Milk Powder futures
    "CF":               "CF",       # Urea proxy (CF Industries)
    "MLM":              "MLM",      # Clinker proxy (Martin Marietta Materials)
}


def get_historical_prices(
    symbol: str,
    start: datetime,
    end: datetime,
    api_token: Optional[str] = None,
) -> List[Dict]:
    """
    Fetch historical OHLCV candles using yfinance.
    Returns a list of { "date": ISO8601, "price": float }.
    Returns an empty list on any error so callers can handle gracefully.
    """
    ticker = YFINANCE_TICKERS.get(symbol)
    if not ticker:
        # Fallback: strip any exchange prefix (e.g. "OANDA:XAU_USD" → "XAU_USD")
        ticker = symbol.split(":")[-1] if ":" in symbol else symbol

    import logging
    logger = logging.getLogger(__name__)
    logger.info(f"[historical] Fetching {symbol} → {ticker}")

    try:
        data = yf.download(ticker, start=start, end=end, progress=False, auto_adjust=True)

        if data.empty:
            logger.warning(f"[historical] No data for ticker={ticker}")
            return []

        # Vectorized dataframe processing for performance optimization (replacing iterrows)
        # Flatten MultiIndex columns if present (yfinance returns MultiIndex occasionally)
        df_clean = data.copy()
        if isinstance(df_clean.columns, pd.MultiIndex):
            df_clean.columns = df_clean.columns.get_level_values(0)

        # Reset index to make the date accessible as a column
        # yfinance typically uses 'Date' as the index name
        df_clean = df_clean.reset_index(names='date')
        if 'date' not in df_clean.columns:
             # Fallback if names='date' didn't work as expected
             date_col = df_clean.columns[0]
             df_clean = df_clean.rename(columns={date_col: 'date'})

        # Convert date to formatted string and rename columns
        df_clean['date'] = df_clean['date'].dt.strftime("%Y-%m-%dT%H:%M:%S")
        df_clean = df_clean.rename(columns={
            'Open': 'open',
            'High': 'high',
            'Low': 'low',
            'Close': 'price',
            'Volume': 'volume'
        })

        # Convert numeric columns to float explicitly
        for col in ['open', 'high', 'low', 'price', 'volume']:
            if col in df_clean.columns:
                df_clean[col] = df_clean[col].astype(float)

        # Select required columns and convert to list of dicts
        cols = ['date', 'open', 'high', 'low', 'price', 'volume']
        # Only keep columns that actually exist to avoid KeyError
        cols = [c for c in cols if c in df_clean.columns]
        result = df_clean[cols].to_dict('records')

        logger.info(f"[historical] Retrieved {len(result)} points for {ticker}")
        return result

    except Exception as e:
        logger.error(f"[historical] Error fetching {ticker}: {e}")
        return []


if __name__ == "__main__":
    from datetime import timedelta
    end = datetime.now()
    start = end - timedelta(days=30)
    res = get_historical_prices("OANDA:XAU_USD", start, end)
    print(res[:5])