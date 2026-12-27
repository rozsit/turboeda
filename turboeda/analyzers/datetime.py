from __future__ import annotations

from typing import Any

import pandas as pd


def analyze_datetime(df: pd.DataFrame, roles: dict[str, list[str]], dates: dict[str, dict] | None = None) -> dict[str, Any]:
    """Basic stats of the datetime columns (already converted by `prepare_types`)."""
    dates = dates or {}
    columns: list[dict[str, Any]] = []
    for col in roles.get("datetime", []):
        s = df[col]
        valid = s.dropna()
        info = dates.get(col, {})
        n_unparsed = info.get("n_unparsed", 0)
        columns.append(
            {
                "name": col,
                "n_nonnull": int(len(valid)),
                "n_null": int(s.isna().sum()) - n_unparsed,
                "pct_null": float((s.isna().sum() - n_unparsed) / len(s) * 100) if len(s) else 0.0,
                "n_unparsed": n_unparsed,
                "min": valid.min().isoformat() if len(valid) else None,
                "max": valid.max().isoformat() if len(valid) else None,
                "examples": [str(x) for x in valid.head(3)],
                "format": info.get("format"),
                "ambiguous": info.get("ambiguous", False),
            }
        )
    return {"n_cols": len(columns), "columns": columns}
