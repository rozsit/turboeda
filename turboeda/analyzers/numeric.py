from __future__ import annotations

import numpy as np
import pandas as pd


def to_float(s: pd.Series) -> pd.Series:
    """Any numeric column as plain float64, with infinities treated as missing."""
    values = s.to_numpy(dtype="float64", na_value=np.nan)
    return pd.Series(np.where(np.isfinite(values), values, np.nan), index=s.index, name=s.name)


def analyze_numeric(df: pd.DataFrame, roles: dict) -> dict:
    """Numeric distributions and outlier summary (IQR)."""
    out: dict[str, dict] = {}
    for col in roles.get("numeric", []):
        s = to_float(df[col])
        with np.errstate(over="ignore"):  # huge values (~1e300) overflow the std to inf
            desc = s.describe(percentiles=[0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99]).to_dict()
        q1, q3 = desc["25%"], desc["75%"]
        iqr = q3 - q1
        lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        out[col] = {
            "describe": {k: (float(v) if pd.notna(v) else None) for k, v in desc.items()},
            "iqr_outliers": int(((s < lower) | (s > upper)).sum()),
            "n_missing": int(df[col].isna().sum()),
        }
    return out
