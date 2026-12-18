import pandas as pd
import plotly.graph_objects as go


def calculate_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calculate common technical indicators: SMA, EMA, RSI, Bollinger Bands.
    Expects 'df' to have a 'price' column.
    """
    if df.empty or "price" not in df.columns:
        return df

    # Bolt Optimization: Extract 'price' column to fix NameError in EMA_20 calculation
    # and reuse for all indicators.
    price = df["price"]

    # Bolt Optimization: Cache the 20-period rolling window to avoid redundant O(N) operations
    # and re-creation overhead since both SMA_20 and BB_Std use the exact same window.
    rolling_20 = price.rolling(window=20)

    # SMA
    df["SMA_20"] = rolling_20.mean()
    df["SMA_50"] = price.rolling(window=50).mean()
    # Cache the price column to avoid dictionary lookups
    price = df["price"]

    # Cache the 20-period rolling window to avoid redundant O(N) operations
    # since both SMA_20 and BB_Std use the exact same window.
    rolling_20 = price.rolling(window=20)

    # SMA
    df["SMA_20"] = rolling_20.mean()
    df["SMA_50"] = price.rolling(window=50).mean()
    sma_20 = rolling_20.mean()
    df["SMA_20"] = sma_20
    df["SMA_50"] = price.rolling(window=50).mean()

    # Store sma_20 in a variable to avoid dictionary lookups during BB calculation
    sma_20 = rolling_20.mean()

    # SMA
    df["SMA_20"] = sma_20
    df["SMA_50"] = price.rolling(window=50).mean()

    # Cache price column to variable for speed
    price = df["price"]

    # EMA
    df["EMA_20"] = df["price"].ewm(span=20, adjust=False).mean()

    # RSI (14)
    delta = df["price"].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    delta = price.diff()

    # Use vectorized .clip() which is faster than .where() and properly handles NaNs
    gain = delta.clip(lower=0).fillna(0).rolling(window=14).mean()
    loss = -delta.clip(upper=0).fillna(0).rolling(window=14).mean()
    gain = delta.clip(lower=0).fillna(0).rolling(window=14).mean()
    loss = (-delta.clip(upper=0)).fillna(0).rolling(window=14).mean()
    rs = gain / loss
    df["RSI_14"] = (100 - (100 / (1 + rs))).fillna(50)

    # Bollinger Bands (20, 2)
    df["BB_Mid"] = sma_20  # Reuse SMA_20 calculation
    bb_std = rolling_20.std()
    df["BB_Std"] = bb_std
    bb_std = rolling_20.std()
    df["BB_Mid"] = sma_20
    df["BB_Std"] = bb_std

    # Calculate bb_std * 2 once to avoid redundant O(N) series multiplication
    bb_std_2 = bb_std * 2
    df["BB_Upper"] = sma_20 + bb_std_2
    df["BB_Lower"] = sma_20 - bb_std_2
    df["BB_Upper"] = sma_20 + (bb_std * 2)
    df["BB_Lower"] = sma_20 - (bb_std * 2)

    return df


def add_indicators_to_fig(fig: go.Figure, df: pd.DataFrame, selected_indicators: list[str]):
    """
    Adds traces for selected technical indicators to an existing Plotly figure.
    """
    if df.empty:
        return

    # Secondary Y-axis for RSI if needed, but for now let's plot overlays on the main price chart
    # Note: RSI is 0-100, while prices vary. We might need a subplot for RSI.

    # Simple Overlays
    if "SMA 20" in selected_indicators:
        fig.add_trace(go.Scatter(x=df["date"], y=df["SMA_20"], name="SMA 20", line={"color": "#ff9f43", "width": 1.5}))

    if "SMA 50" in selected_indicators:
        fig.add_trace(go.Scatter(x=df["date"], y=df["SMA_50"], name="SMA 50", line={"color": "#ee5253", "width": 1.5}))

    if "EMA 20" in selected_indicators:
        fig.add_trace(
            go.Scatter(
                x=df["date"], y=df["EMA_20"], name="EMA 20", line={"color": "#5f27cd", "width": 1.5, "dash": "dash"}
            )
        )

    if "Bollinger Bands" in selected_indicators:
        fig.add_trace(
            go.Scatter(
                x=df["date"], y=df["BB_Upper"], name="BB Upper", line={"color": "rgba(173, 216, 230, 0.4)", "width": 1}
            )
        )
        fig.add_trace(
            go.Scatter(
                x=df["date"],
                y=df["BB_Lower"],
                name="BB Lower",
                line={"color": "rgba(173, 216, 230, 0.4)", "width": 1},
                fill="tonexty",
                fillcolor="rgba(173, 216, 230, 0.1)",
            )
        )

    # RSI usually needs its own subplot or a separate plot area.
    # For now, let's keep it simple. If RSI is selected, we might want to return it as a separate info if we can't subplot easily here without refactoring the whole fig creation.
    # Actually, let's just add it as a trace for now, though scales will be off.
    # A better way is to handle subplots in the caller or here.
    if "RSI 14" in selected_indicators:
        fig.add_trace(
            go.Scatter(x=df["date"], y=df["RSI_14"], name="RSI 14", yaxis="y2", line={"color": "yellow", "width": 1.5})
        )
        fig.update_layout(
            yaxis2={"title": "RSI", "overlaying": "y", "side": "right", "range": [0, 100], "showgrid": False}
        )


def get_latest_indicators(df: pd.DataFrame) -> dict:
    """
    Extract the most recent technical indicators from the DataFrame.
    """
    if df.empty:
        return {}

    last_row = df.iloc[-1]
    indicators = {}

    # Map column names to friendly keys
    mapping = {
        "SMA_20": "sma_20",
        "SMA_50": "sma_50",
        "EMA_20": "ema_20",
        "RSI_14": "rsi_14",
        "BB_Upper": "bb_upper",
        "BB_Mid": "bb_mid",
        "BB_Lower": "bb_lower",
    }

    for col, key in mapping.items():
        if col in last_row:
            val = last_row[col]
            indicators[key] = float(val) if pd.notnull(val) else None

    return indicators
