"""Plotly figures for the report.

Every chart is built from aggregates (bins, quartiles, counts) or a small sample,
never from the raw column, so the report stays small however many rows there are.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.offline import get_plotlyjs_version
from plotly.subplots import make_subplots

from ..analyzers.numeric import to_float

PLOTLY_JS_URL = f"https://cdn.plot.ly/plotly-{get_plotlyjs_version()}.min.js"

_THEMES = {
    "dark": {"template": "plotly_dark", "bg": "#1a1f2a", "grid": "#2a3140", "text": "#cfd6e0", "mark": "#338ced", "mid": "#383838"},
    "light": {"template": "plotly_white", "bg": "#ffffff", "grid": "#eaeaea", "text": "#111111", "mark": "#257de0", "mid": "#efefef"},
}
_BINS = 50
_MAX_OUTLIER_POINTS = 200
_MAX_SCATTER_POINTS = 3000
_MAX_PAIR_PLOTS = 6
_MAX_BOX_GROUPS = 10
_MAX_LABEL = 28


def _style(theme: str) -> dict[str, str]:
    return _THEMES.get((theme or "dark").lower(), _THEMES["dark"])


def _short(label: Any) -> str:
    text = str(label)
    return text if len(text) <= _MAX_LABEL else text[: _MAX_LABEL - 1] + "…"


def _esc(label: Any) -> str:
    """Plotly interprets some HTML in labels; show column names literally."""
    return str(label).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _finish(fig: go.Figure, theme: str, height: int, **layout: Any) -> str:
    t = _style(theme)
    fig.update_layout(
        template=t["template"], paper_bgcolor=t["bg"], plot_bgcolor=t["bg"], font_color=t["text"],
        height=height, margin=dict(l=10, r=20, t=20, b=10), showlegend=False, bargap=0.15,
    )
    fig.update_xaxes(gridcolor=t["grid"], zeroline=False, automargin=True)
    fig.update_yaxes(gridcolor=t["grid"], zeroline=False, automargin=True)
    fig.update_layout(**layout)
    return fig.to_html(include_plotlyjs=False, full_html=False, config={"responsive": True, "displaylogo": False})


def _box_stats(s: pd.Series) -> dict[str, Any] | None:
    """Quartiles, 1.5×IQR fences and a capped set of outliers (extremes always kept)."""
    v = np.sort(s.dropna().to_numpy())
    if not len(v):
        return None
    q1, med, q3 = np.percentile(v, [25, 50, 75])
    lo, hi = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
    inside = v[(v >= lo) & (v <= hi)]
    outliers = v[(v < lo) | (v > hi)]
    if len(outliers) > _MAX_OUTLIER_POINTS:
        outliers = outliers[np.linspace(0, len(outliers) - 1, _MAX_OUTLIER_POINTS).astype(int)]
    low, high = float(min(inside[0], q1)), float(max(inside[-1], q3))
    return {
        "q1": float(q1), "median": float(med), "q3": float(q3), "low": low, "high": high,
        # Plotly draws no box at all without points; the fences themselves stay invisible
        "points": [low, high, *outliers.tolist()],
    }


def missing_values(df: pd.DataFrame, theme: str = "dark", max_cols: int = 40) -> str | None:
    """Share of missing values per column. None if nothing is missing."""
    pct = (df.isna().mean() * 100).sort_values(ascending=False)
    pct = pct[pct > 0].head(max_cols)[::-1]
    if pct.empty:
        return None
    pos = list(range(len(pct)))
    fig = go.Figure(go.Bar(
        x=pct.tolist(), y=pos, orientation="h", marker_color=_style(theme)["mark"],
        text=[f"{v:.1f}%" if v >= 0.1 else "<0.1%" for v in pct], textposition="outside", cliponaxis=False,
        hovertext=[_esc(c) for c in pct.index], hovertemplate="%{hovertext}: %{x:.2f}% missing<extra></extra>",
    ))
    fig.update_yaxes(tickvals=pos, ticktext=[_esc(_short(c)) for c in pct.index])
    fig.update_xaxes(range=[0, min(110, float(pct.max()) * 1.15)], ticksuffix="%")
    return _finish(fig, theme, height=90 + 28 * len(pct), xaxis_title="missing values", yaxis_showgrid=False)


def numeric_distributions(df: pd.DataFrame, cols: list[str], theme: str = "dark") -> list[dict]:
    """Box plot above a histogram on a shared axis, per numeric column."""
    out = []
    color = _style(theme)["mark"]
    for c in cols:
        s = to_float(df[c]).dropna()
        box = _box_stats(s)
        if box is None:
            continue
        values = s.to_numpy()
        # Whole numbers with few distinct values get one bar each
        lo, hi = float(values.min()), float(values.max())
        if hi - lo < _BINS and np.all(values == np.floor(values)):
            edges = np.arange(lo - 0.5, hi + 1.5)
        else:
            edges = np.linspace(lo, hi, _BINS + 1)
            if not np.all(np.diff(edges) > 0):  # range too narrow for float precision
                edges = np.array([lo - 0.5, hi + 0.5])
        counts, edges = np.histogram(values, bins=edges)

        fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.22, 0.78], vertical_spacing=0.03)
        fig.add_trace(go.Box(
            q1=[box["q1"]], median=[box["median"]], q3=[box["q3"]],
            lowerfence=[box["low"]], upperfence=[box["high"]],
            x=[box["points"]], y=[0], orientation="h", boxpoints="outliers",
            marker=dict(color=color, size=4, opacity=0.6), line_width=2, name="", hoverinfo="x",
        ), row=1, col=1)
        fig.add_trace(go.Bar(
            x=((edges[:-1] + edges[1:]) / 2).tolist(), y=counts.tolist(), width=np.diff(edges).tolist(),
            marker=dict(color=color, line=dict(width=1, color=_style(theme)["bg"])),
            customdata=np.column_stack([edges[:-1], edges[1:]]).tolist(),
            hovertemplate="%{customdata[0]:.4~g} – %{customdata[1]:.4~g}<br>%{y:,} rows<extra></extra>",
        ), row=2, col=1)
        fig.update_yaxes(visible=False, row=1, col=1)
        pad = (edges[-1] - edges[0]) * 0.02
        fig.update_xaxes(range=[edges[0] - pad, edges[-1] + pad])
        fig.update_yaxes(title_text="rows", row=2, col=1)
        out.append({"col": c, "div": _finish(fig, theme, height=360, bargap=0)})
    return out


def categorical_bars(df: pd.DataFrame, cols: list[str], theme: str = "dark") -> list[dict]:
    """Bar chart of the 30 most frequent categories per column."""
    out = []
    for c in cols:
        vc = df[c].astype("string").value_counts(dropna=True).head(30)
        if vc.empty:
            continue
        pos = list(range(len(vc)))
        fig = go.Figure(go.Bar(
            x=pos, y=[int(v) for v in vc], marker_color=_style(theme)["mark"],
            hovertext=[_esc(v) for v in vc.index], hovertemplate="%{hovertext}<br>%{y:,} rows<extra></extra>",
        ))
        fig.update_xaxes(tickvals=pos, ticktext=[_esc(_short(v)) for v in vc.index], showgrid=False)
        # A few bars should not fill the whole width
        fig.update_xaxes(range=[-0.5, max(len(vc), 8) - 0.5])
        out.append({"col": c, "div": _finish(fig, theme, height=340, yaxis_title="rows")})
    return out


def records_over_time(df: pd.DataFrame, cols: list[str], theme: str = "dark") -> list[dict]:
    """Number of rows per hour/day/week/month/year, whichever suits the time span."""
    out = []
    for c in cols:
        s = df[c].dropna()
        if s.empty:
            continue
        days = (s.max() - s.min()).total_seconds() / 86400
        if 0 < days <= 2:
            unit, code = "hour", "h" if pd.__version__ >= "2.2" else "H"
        elif days <= 92:
            unit, code = "day", "D"
        elif days <= 731:
            unit, code = "week", "W"
        elif days <= 40 * 366:
            unit, code = "month", "M"
        else:
            unit, code = "year", "Y"
        periods = s.dt.to_period(code)
        counts = periods.value_counts()
        counts = counts.reindex(pd.period_range(periods.min(), periods.max(), freq=periods.dt.freq), fill_value=0)
        x = [p.start_time.isoformat() for p in counts.index]
        few = len(counts) <= 60
        fig = go.Figure(go.Scatter(
            x=x, y=[int(v) for v in counts], mode="lines+markers" if few else "lines",
            line=dict(color=_style(theme)["mark"], width=2), marker_size=8 if few else None,
            hovertemplate="%{x}<br>%{y:,} rows<extra></extra>",
        ))
        out.append({
            "col": c, "unit": unit,
            "div": _finish(fig, theme, height=320, yaxis=dict(title="rows", rangemode="tozero"), hovermode="x"),
        })
    return out


def correlation_heatmap(corr_input: dict | pd.DataFrame | None, theme: str = "dark") -> str | None:
    """Heatmap of a correlation matrix, or None with fewer than 2 usable columns."""
    if corr_input is None:
        return None
    m = pd.DataFrame(corr_input)
    keep = m.columns[m.notna().any(axis=0)]
    m = m.loc[keep, keep]
    n = len(keep)
    if n < 2:
        return None
    t = _style(theme)
    names = [_esc(c) for c in keep]
    pos = list(range(n))
    fig = go.Figure(go.Heatmap(
        z=[[None if pd.isna(v) else float(v) for v in row] for row in m.to_numpy()], x=pos, y=pos,
        zmin=-1, zmax=1, colorscale=[[0, "#2370cd"], [0.5, t["mid"]], [1, "#dc3c3d"]],
        xgap=1 if n <= 60 else 0, ygap=1 if n <= 60 else 0,
        texttemplate="%{z:.2f}" if n <= 15 else None, colorbar=dict(title="corr", thickness=12),
        customdata=[[f"{a} × {b}" for b in names] for a in names],
        hovertemplate="%{customdata}: %{z:.3f}<extra></extra>",
    ))
    ticks = dict(tickvals=pos, ticktext=[_esc(_short(c)) for c in keep], showgrid=False)
    fig.update_xaxes(**ticks)
    fig.update_yaxes(**ticks, autorange="reversed")
    return _finish(fig, theme, height=min(1200, 200 + 34 * n))


def scatter_pairs(df: pd.DataFrame, pearson: dict | None, theme: str = "dark") -> list[dict]:
    """Scatter plots of the most strongly correlated numeric pairs."""
    if not pearson:
        return []
    m = pd.DataFrame(pearson)
    names = list(m.columns)
    a = m.to_numpy(dtype="float64")
    pairs = [(abs(a[i, j]), i, j) for i in range(len(names)) for j in range(i) if not np.isnan(a[i, j])]
    pairs.sort(key=lambda p: -p[0])
    out = []
    for strength, i, j in pairs[:_MAX_PAIR_PLOTS]:
        if strength < 0.1:  # nothing worth showing
            break
        x, y = names[j], names[i]
        pts = pd.DataFrame({"x": to_float(df[x]), "y": to_float(df[y])}).dropna()
        if len(pts) > _MAX_SCATTER_POINTS:
            pts = pts.sample(_MAX_SCATTER_POINTS, random_state=42)
        fig = go.Figure(go.Scattergl(
            x=pts["x"].tolist(), y=pts["y"].tolist(), mode="markers",
            marker=dict(color=_style(theme)["mark"], size=6, opacity=0.45),
            hovertemplate="%{x}, %{y}<extra></extra>",
        ))
        out.append({
            "col": f"{x} × {y}", "r": float(a[i, j]), "n": len(pts),
            "div": _finish(fig, theme, height=400, xaxis_title=_esc(x), yaxis_title=_esc(y)),
        })
    return out


def category_boxplots(df: pd.DataFrame, cat_cols: list[str], num_cols: list[str], theme: str = "dark") -> list[dict]:
    """Box plots of a numeric column per category, for the pairs that differ the most.

    Pairs are ranked by eta squared: the share of variance explained by the category.
    """
    numbers = {n: to_float(df[n]) for n in num_cols}
    ranked = []
    for c in cat_cols:
        labels = df[c].astype("string")
        top = labels.value_counts().head(_MAX_BOX_GROUPS).index
        if len(top) < 2:
            continue
        labels = labels.where(labels.isin(top))
        for n, s in numbers.items():
            g = s[labels.notna() & s.notna()]
            total = float(((g - g.mean()) ** 2).sum())
            if len(g) < 10 or total <= 0:
                continue
            stats = g.groupby(labels[g.index]).agg(["mean", "count"])
            if stats["count"].mean() < 5:  # too few rows per box to mean anything
                continue
            eta = float((stats["count"] * (stats["mean"] - g.mean()) ** 2).sum()) / total
            if eta < 0.01:  # the groups do not differ
                continue
            ranked.append((eta, c, n, labels, list(top)))
    ranked.sort(key=lambda r: -r[0])

    out = []
    color = _style(theme)["mark"]
    for eta, c, n, labels, top in ranked[:_MAX_PAIR_PLOTS]:
        boxes = [(k, _box_stats(numbers[n][(labels == k).fillna(False).astype(bool)])) for k in top]
        boxes = [(k, b) for k, b in boxes if b]
        pos = list(range(len(boxes)))
        fig = go.Figure(go.Box(
            x=pos, q1=[b["q1"] for _, b in boxes], median=[b["median"] for _, b in boxes],
            q3=[b["q3"] for _, b in boxes], lowerfence=[b["low"] for _, b in boxes],
            upperfence=[b["high"] for _, b in boxes], y=[b["points"] for _, b in boxes],
            boxpoints="outliers", marker=dict(color=color, size=4, opacity=0.6), line_width=2, name="", hoverinfo="y",
        ))
        fig.update_xaxes(tickvals=pos, ticktext=[_esc(_short(k)) for k, _ in boxes], showgrid=False)
        out.append({"col": f"{n} by {c}", "eta": eta, "div": _finish(fig, theme, height=400, yaxis_title=_esc(n))})
    return out
