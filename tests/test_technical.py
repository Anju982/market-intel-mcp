import numpy as np
import pandas as pd

from app.core.technical import calculate_indicators


def test_calculate_indicators():
    df = pd.DataFrame({'price': np.random.randn(100)})
    orig_df = df.copy()

    # Run the original calculation
    result = calculate_indicators(orig_df)

    assert 'SMA_20' in result.columns
    assert 'SMA_50' in result.columns
    assert 'EMA_20' in result.columns
    assert 'RSI_14' in result.columns
    assert 'BB_Mid' in result.columns
    assert 'BB_Std' in result.columns
    assert 'BB_Upper' in result.columns
    assert 'BB_Lower' in result.columns
