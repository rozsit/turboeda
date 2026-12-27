from __future__ import annotations

import pandas as pd

from .numeric import to_float


def analyze_correlations(df: pd.DataFrame, roles: dict, max_cols: int | None = 40) -> dict:
    """Pearson and Spearman correlations for numeric columns (capped to max_cols)."""
    numeric_cols = roles.get("numeric", [])[:max_cols]
    if len(numeric_cols) < 2:
        return {"pearson": None, "spearman": None, "columns": numeric_cols}
    sub = pd.DataFrame({c: to_float(df[c]) for c in numeric_cols})
    return {
        "pearson": sub.corr(method="pearson").round(3).to_dict(),
        "spearman": sub.corr(method="spearman").round(3).to_dict(),
        "columns": numeric_cols,
    }
