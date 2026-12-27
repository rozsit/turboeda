from __future__ import annotations

import re
import warnings

import pandas as pd

ISO = "ISO8601"

# Order matters: on a tie the earlier format wins, so 03/04/2024 is read the
# American way (March 4) unless another value in the column rules that out.
_DATES = (
    "%Y/%m/%d", "%Y.%m.%d", "%Y.%m.%d.", "%Y. %m. %d.",
    "%m/%d/%Y", "%d/%m/%Y",
    "%m-%d-%Y", "%d-%m-%Y",
    "%d.%m.%Y",
    "%m/%d/%y", "%d/%m/%y",
)
_TIMES = ("", " %H:%M:%S", " %H:%M", " %I:%M:%S %p", " %I:%M %p")
_FORMATS = tuple(d + t for d in _DATES for t in _TIMES)

_DAY_MONTH_TWINS = (("%m/%d/", "%d/%m/"), ("%m-%d-", "%d-%m-"))

_DATE_HINT = re.compile(r"\d{4}[-/.]\s?\d{1,2}[-/.]\s?\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|[A-Za-z]{3,}.*\d{4}")
_HAS_OFFSET = re.compile(r"\d{2}:\d{2}.*(?:Z|[+-]\d{2}:?\d{2})$")


def _parse(values: pd.Series, fmt: str | None) -> pd.Series:
    """Parse text with one format (None = free-form). Bad values become NaT."""
    utc = fmt in (ISO, None) and bool(values.str.contains(_HAS_OFFSET).any())
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        parsed = pd.to_datetime(values, format=fmt or "mixed", errors="coerce", utc=utc)
    return parsed.dt.tz_localize(None) if utc else parsed


def _twin(fmt: str) -> str | None:
    for us, uk in _DAY_MONTH_TWINS:
        if fmt.startswith(us):
            return fmt.replace(us, uk, 1)
        if fmt.startswith(uk):
            return fmt.replace(uk, us, 1)
    return None


def parse_datetime_text(s: pd.Series, threshold: float = 0.8) -> tuple[pd.Series, dict] | None:
    """Parse a text column as datetime, or return None if it does not look like one.

    The info dict holds the format used, how many values could not be parsed,
    and whether the day/month order was ambiguous.
    """
    text = s.dropna().astype(str).str.strip()
    if text.empty:
        return None
    sample = text.head(500)
    if sample.str.contains(_DATE_HINT).mean() < threshold:
        return None

    candidates: list[str | None] = [f for f in (ISO, *_FORMATS) if _parse(sample, f).notna().mean() >= 0.2]
    if not candidates:
        candidates = [None]

    # Decide on the full column: a '25/04/2024' far down settles the day/month order
    unique = pd.Series(text.unique())
    ratios = {f: float(_parse(unique, f).notna().mean()) for f in candidates}
    best = max(candidates, key=lambda f: ratios[f])  # max() keeps the first on ties
    if ratios[best] < threshold and best is not None:
        ratios[None] = float(_parse(unique, None).notna().mean())
        best = None
    if ratios[best] < threshold:
        return None

    parsed = _parse(text, best)
    twin = _twin(best) if best else None
    info = {
        "format": best or "mixed",
        "n_unparsed": int(parsed.isna().sum()),
        "ambiguous": twin is not None and ratios.get(twin, 0.0) == ratios[best],
    }
    return parsed.reindex(s.index), info


def prepare_types(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, list[str]], dict[str, dict]]:
    """Infer the role of every column and convert date-like text to datetime.

    Returns (converted DataFrame, roles, info about the parsed date columns).
    """
    roles: dict[str, list[str]] = {"numeric": [], "categorical": [], "datetime": [], "text": []}
    dates: dict[str, dict] = {}
    converted: dict[str, pd.Series] = {}
    max_categories = min(100, max(10, int(0.2 * len(df))))
    types = pd.api.types

    for col in df.columns:
        s = df[col]
        if types.is_bool_dtype(s) or isinstance(s.dtype, pd.CategoricalDtype):
            roles["categorical"].append(col)
        elif types.is_complex_dtype(s):
            roles["text"].append(col)
        elif types.is_numeric_dtype(s):
            roles["numeric"].append(col)
        elif types.is_datetime64_any_dtype(s):
            roles["datetime"].append(col)
            if getattr(s.dt, "tz", None) is not None:
                converted[col] = s.dt.tz_localize(None)
        elif s.dtype == object or types.is_string_dtype(s):
            result = parse_datetime_text(s)
            if result is not None:
                converted[col], dates[col] = result
                roles["datetime"].append(col)
            elif s.nunique(dropna=True) <= max_categories:
                roles["categorical"].append(col)
            else:
                roles["text"].append(col)
        else:
            roles["text"].append(col)

    return (df.assign(**converted) if converted else df), roles, dates


def infer_types(df: pd.DataFrame) -> dict[str, list[str]]:
    """Infer logical roles for variables: numeric, categorical, datetime, text."""
    return prepare_types(df)[1]
