from __future__ import annotations

import codecs
import csv
import re
from collections import Counter
from pathlib import Path
from typing import Any

import chardet
import pandas as pd

_TEXT_SUFFIXES = (".csv", ".txt", ".tsv")
_SAMPLE_BYTES = 256 * 1024
_SAMPLE_LINES = 200

_DECIMAL_COMMA = re.compile(r"^[+-]?(\d+|\d{1,3}([. \u00a0\u202f]\d{3})+),\d+$")
_DECIMAL_POINT = re.compile(r"^[+-]?(\d+|\d{1,3}(,\d{3})+)\.\d+$")
_LOOKS_LIKE_THOUSANDS = re.compile(r"^[+-]?[1-9]\d{0,2},\d{3}$")

# Whole-column checks for numbers that contain a thousands separator
_GROUPED_EN = r"[+-]?(?:\d+|[1-9]\d{0,2}(?:,\d{3})+)(?:\.\d+)?"
_GROUPED_EU = r"[+-]?(?:\d+|[1-9]\d{0,2}(?:[. \u00a0\u202f]\d{3})+)(?:,\d+)?"


# ---------- encoding ----------

def _is_utf8(path: Path) -> bool:
    """Validate the WHOLE file, so a late accented character cannot surprise us."""
    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        with open(path, "rb") as f:
            while chunk := f.read(1 << 20):
                decoder.decode(chunk)
        decoder.decode(b"", final=True)
        return True
    except UnicodeDecodeError:
        return False


def _decodes(path: Path, encoding: str) -> bool:
    try:
        with open(path, encoding=encoding) as f:
            while f.read(1 << 20):
                pass
        return True
    except (UnicodeError, LookupError):
        return False


def detect_encoding(path: str | Path) -> str:
    """Detect the encoding of a text file. UTF-8 is preferred whenever it is valid."""
    path = Path(path)
    with open(path, "rb") as f:
        head = f.read(4)
    if head.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    if head.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"
    if _is_utf8(path):
        return "utf-8"

    # Not UTF-8: look only at the lines that carry non-ASCII bytes
    lines: list[bytes] = []
    size = 0
    with open(path, "rb") as f:
        for line in f:
            if not line.isascii():
                lines.append(line)
                size += len(line)
                if size > _SAMPLE_BYTES:
                    break
    raw = b"".join(lines)

    # Hungarian ő/ű (F5/FB, D5/DB) are the giveaway of cp1250. In cp1252 the same
    # bytes are õ/û, so skip this if ã/ê/ô suggest Portuguese or French text.
    present = set(raw)
    if present & {0xF5, 0xFB, 0xD5, 0xDB} and not present & {0xE3, 0xEA, 0xF4}:
        if _decodes(path, "cp1250"):
            return "cp1250"

    guess = chardet.detect(raw)
    enc = (guess.get("encoding") or "").lower()
    if enc and enc != "ascii" and (guess.get("confidence") or 0) >= 0.7 and _decodes(path, enc):
        return enc
    return "cp1252" if _decodes(path, "cp1252") else "latin-1"


# ---------- delimiter and decimal mark ----------

def _sample_text(path: Path, encoding: str) -> str:
    with open(path, encoding=encoding, errors="replace", newline="") as f:
        text = f.read(_SAMPLE_BYTES)
        truncated = bool(f.read(1))
    if truncated and "\n" in text:
        text = text[: text.rfind("\n") + 1]  # drop the line that was cut in half
    return text


def _rows(text: str, sep: str) -> list[list[str]]:
    rows: list[list[str]] = []
    try:
        for row in csv.reader(text.splitlines(keepends=True), delimiter=sep):
            if row:
                rows.append(row)
            if len(rows) >= _SAMPLE_LINES:
                break
    except csv.Error:
        pass
    return rows


def detect_separator(text: str) -> str:
    """Pick the delimiter that splits header and rows consistently. Falls back to comma."""
    best, best_score = ",", 0.0
    for sep in (",", ";", "\t", "|"):  # comma first: it wins ties
        rows = _rows(text, sep)
        if not rows or len(rows[0]) < 2:
            continue
        width = len(rows[0])
        score = sum(len(r) == width for r in rows) / len(rows)
        if score > best_score:
            best, best_score = sep, score
    return best


def detect_decimal(text: str, sep: str) -> str:
    """Return ',' only if the file clearly uses decimal commas; otherwise '.'."""
    if sep == ",":
        return "."
    counts: Counter[str] = Counter()
    for row in _rows(text, sep)[1:]:
        for cell in row:
            cell = cell.strip()
            if _DECIMAL_POINT.match(cell):
                counts["point"] += 1
            elif _DECIMAL_COMMA.match(cell):
                # '1,234' is ambiguous unless the file is semicolon separated
                if sep == ";" or not _LOOKS_LIKE_THOUSANDS.match(cell):
                    counts["comma"] += 1
    return "," if counts["comma"] > counts["point"] else "."


def _convert_grouped_numbers(df: pd.DataFrame, decimal: str) -> pd.DataFrame:
    """Turn text such as '1,234.50' (or '1 234,50') into numbers if the whole column fits."""
    pattern = _GROUPED_EU if decimal == "," else _GROUPED_EN
    for col in df.columns:
        s = df[col]
        if not (s.dtype == object or pd.api.types.is_string_dtype(s)):
            continue
        values = s.dropna()
        # Cheap check on a few rows first: most text columns are ruled out here
        if values.empty or not values.head(100).astype(str).str.strip().str.fullmatch(pattern).all():
            continue
        if not values.map(lambda v: isinstance(v, str)).all():
            continue
        values = values.str.strip()
        # Without a comma this could be a phone number or an ID: leave it alone
        if not values.str.contains(",", regex=False).any():
            continue
        if not values.str.fullmatch(pattern).all():
            continue
        if decimal == ",":
            values = values.str.replace(r"[. \u00a0\u202f]", "", regex=True).str.replace(",", ".", regex=False)
        else:
            values = values.str.replace(",", "", regex=False)
        df[col] = pd.to_numeric(values).reindex(df.index)
    return df


def _read_text(path: Path, sep: str | None, encoding: str | None) -> pd.DataFrame:
    enc = encoding or detect_encoding(path)
    text = _sample_text(path, enc)
    skiprows = 0

    # Excel's own hint line, e.g. 'sep=;'
    hint = re.match(r"\ufeff?sep=(.)\r?\n", text)
    if hint:
        skiprows = 1
        text = text[hint.end():]
        sep = sep or hint.group(1)

    if sep is None:
        sep = detect_separator(text)
    elif sep.lower() in ("\\t", "tab"):
        sep = "\t"

    decimal = detect_decimal(text, sep)
    df = pd.read_csv(path, sep=sep, encoding=enc, decimal=decimal, skiprows=skiprows, low_memory=False)
    return _convert_grouped_numbers(df, decimal)


# ---------- public API ----------

def normalize_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Make any DataFrame safe to analyze: unique text column names, hashable values."""
    df = df.copy()
    seen: Counter[str] = Counter()
    names: list[str] = []
    for col in df.columns:
        name = " / ".join(map(str, col)) if isinstance(col, tuple) else str(col)
        unique = name
        while seen[unique]:
            unique = f"{name}.{seen[name]}"
            seen[name] += 1
        seen[unique] += 1
        names.append(unique)
    df.columns = names

    for col in df.columns:
        if df[col].dtype == object:
            unhashable = df[col].map(lambda v: isinstance(v, (list, dict, set)) or hasattr(v, "__array__"))
            if unhashable.any():
                df[col] = df[col].where(~unhashable, df[col].astype(str))
    return df


def load_table(
    data: Any,
    sep: str | None = None,
    sheet: str | None = None,
    sample_rows: int | None = 200_000,
    encoding: str | None = None,
) -> pd.DataFrame:
    """
    Load a CSV/Excel file (or take a DataFrame) and optionally sample it.

    - CSV/TXT/TSV: encoding, delimiter and decimal mark are auto-detected.
      English conventions (comma delimiter, decimal point) win when in doubt.
    - Excel: if `sheet` is None, the FIRST worksheet is used.
    - The row count before sampling is kept in `df.attrs["n_rows_total"]`.
    """
    if isinstance(data, pd.DataFrame):
        df = data
    else:
        path = Path(data)
        if not path.exists():
            raise FileNotFoundError(f"Input file not found: {path}")
        suffix = path.suffix.lower()
        if suffix in _TEXT_SUFFIXES:
            df = _read_text(path, sep, encoding)
        elif suffix in (".xlsx", ".xlsm", ".xls"):
            try:
                df = pd.read_excel(path, sheet_name=0 if sheet is None else sheet)
            except ImportError as e:
                raise ImportError("Reading .xls files requires xlrd. Install it with: pip install xlrd") from e
        else:
            raise ValueError(f"Unsupported file type: '{suffix}'. Use CSV, TSV, TXT, XLSX, XLSM or XLS.")

    n_total = len(df)
    if sample_rows is not None and n_total > sample_rows:
        df = df.sample(n=sample_rows, random_state=42).reset_index(drop=True)
    df = normalize_frame(df)
    df.attrs = {"n_rows_total": n_total}
    return df
