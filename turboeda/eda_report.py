from __future__ import annotations

import html as html_lib
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from .analyzers.categorical import analyze_categorical
from .analyzers.correlation import analyze_correlations
from .analyzers.datetime import analyze_datetime
from .analyzers.numeric import analyze_numeric
from .analyzers.summary import analyze_summary
from .io_loader import load_table
from .report.renderer import HTMLRenderer
from .typerules import prepare_types

AUTO = "auto"

# What "auto" means for each limit. None = no limit.
PROFILES: dict[str, dict[str, int | None]] = {
    "quick": {"sample_rows": 200_000, "max_corr_cols": 40, "max_numeric_plots": 12, "max_categorical_plots": 12},
    "standard": {"sample_rows": 200_000, "max_corr_cols": 40, "max_numeric_plots": 12, "max_categorical_plots": 12},
    "deep": {"sample_rows": None, "max_corr_cols": None, "max_numeric_plots": None, "max_categorical_plots": None},
}


@dataclass(repr=False)
class EDAReport:
    """Core facade to run the EDA pipeline and export an HTML report.

    `input_path` is a CSV/Excel path or a pandas DataFrame. Limits left on "auto"
    follow the profile; an explicit value always wins, and None means no limit.
    """

    input_path: str | Path | pd.DataFrame
    sep: str | None = None                    # None -> auto-detect
    sheet: str | None = None
    sample_rows: int | None | str = AUTO

    # Correlation config
    max_corr_cols: int | None | str = AUTO

    # Plot quotas
    max_numeric_plots: int | None | str = AUTO
    max_categorical_plots: int | None | str = AUTO

    # Theming
    theme: str = "dark"                       # 'dark' or 'light'

    # Auto open options
    auto_save_and_open: bool = False          # if True: run() saves the HTML and opens the browser
    out_path: str | Path | None = None        # custom output path; None -> <input>_report.html
    open_target: str = "tab"                  # 'tab' or 'window'

    profile: str = "standard"                 # 'quick', 'standard' or 'deep'
    encoding: str | None = None               # None -> auto-detect
    height: int = 800                         # height of the inline notebook view in pixels

    _result: dict[str, Any] | None = field(default=None, init=False)
    _df: pd.DataFrame | None = field(default=None, init=False)
    _html: str | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        self.theme = str(self.theme).lower().strip()
        if self.theme not in ("dark", "light"):
            raise ValueError("theme must be 'dark' or 'light'")
        self.profile = str(self.profile).lower().strip()
        if self.profile not in PROFILES:
            raise ValueError("profile must be 'quick', 'standard' or 'deep'")
        for name, value in PROFILES[self.profile].items():
            if isinstance(getattr(self, name), str) and getattr(self, name) == AUTO:
                setattr(self, name, value)

    @property
    def source_name(self) -> str:
        return "DataFrame" if isinstance(self.input_path, pd.DataFrame) else Path(self.input_path).name

    @property
    def default_out_path(self) -> Path:
        if isinstance(self.input_path, pd.DataFrame):
            return Path("dataframe_report.html")
        p = Path(self.input_path)
        return p.with_name(f"{p.stem}_report.html")

    def run(self) -> dict[str, Any]:
        raw = load_table(
            self.input_path, sep=self.sep, sheet=self.sheet, sample_rows=self.sample_rows, encoding=self.encoding
        )
        summary = analyze_summary(raw)
        df, roles, dates = prepare_types(raw)

        if self.profile == "quick":
            corrs: dict[str, Any] = {"pearson": None, "spearman": None, "columns": []}
        else:
            corrs = analyze_correlations(df, roles, max_cols=self.max_corr_cols)

        self._df = df
        self._html = None
        self._result = {
            "summary": summary,
            "roles": roles,
            "numeric": analyze_numeric(df, roles),
            "categorical": analyze_categorical(df, roles),
            "datetime": analyze_datetime(df, roles, dates),
            "correlations": corrs,
        }

        if self.auto_save_and_open:
            self.to_html(self.out_path or self.default_out_path, open_in_browser=True, open_target=self.open_target)

        return self._result

    def render(self) -> str:
        """Return the full report as an HTML string."""
        if self._result is None or self._df is None:
            raise RuntimeError("Call run() before rendering the report.")
        if self._html is None:
            self._html = HTMLRenderer().render(
                result=self._result,
                df=self._df,
                max_numeric_plots=self.max_numeric_plots,
                max_categorical_plots=self.max_categorical_plots,
                theme=self.theme,
                profile=self.profile,
                source_name=self.source_name,
            )
        return self._html

    def to_html(self, out_path: str | Path, open_in_browser: bool = False, open_target: str = "tab") -> None:
        """Write the HTML report. Optionally open it in the default browser."""
        p = Path(out_path)
        p.write_text(self.render(), encoding="utf-8")

        if open_in_browser:
            url = p.resolve().as_uri()
            try:
                if (open_target or "tab").lower() == "tab":
                    webbrowser.open_new_tab(url)
                else:
                    webbrowser.open_new(url)
                print(f"[turboeda] Opening report in default browser: {url}")
            except Exception as e:
                # Do not fail the export if no browser is available (e.g. headless env)
                print(f"[turboeda] Could not open browser automatically: {e}")

    def _repr_html_(self) -> str | None:
        """Show the report under the notebook cell, isolated in an iframe."""
        if self._result is None:
            return None
        doc = html_lib.escape(self.render(), quote=True)
        return (
            f'<iframe srcdoc="{doc}" width="100%" height="{int(self.height)}" '
            'style="border:0;border-radius:8px" title="turboeda report"></iframe>'
        )

    def __repr__(self) -> str:
        if self._result is None:
            return f"EDAReport({self.source_name!r}, not run yet)"
        s = self._result["summary"]
        return f"EDAReport({self.source_name!r}, rows={s['n_rows']}, columns={s['n_cols']})"


def eda(
    data: str | Path | pd.DataFrame,
    out_path: str | Path | None = None,
    *,
    open_browser: bool = False,
    sep: str | None = None,
    sheet: str | None = None,
    encoding: str | None = None,
    sample_rows: int | None | str = AUTO,
    max_corr_cols: int | None | str = AUTO,
    max_numeric_plots: int | None | str = AUTO,
    max_categorical_plots: int | None | str = AUTO,
    theme: str = "dark",
    profile: str = "standard",
    height: int = 800,
) -> EDAReport:
    """Analyze a CSV/Excel file or a DataFrame in one call.

    In a notebook the report appears under the cell. A file is written only if
    `out_path` is given or `open_browser=True`.
    """
    report = EDAReport(
        input_path=data,
        sep=sep,
        sheet=sheet,
        encoding=encoding,
        sample_rows=sample_rows,
        max_corr_cols=max_corr_cols,
        max_numeric_plots=max_numeric_plots,
        max_categorical_plots=max_categorical_plots,
        theme=theme,
        profile=profile,
        height=height,
        out_path=out_path,
    )
    report.run()
    if out_path is not None or open_browser:
        report.to_html(out_path or report.default_out_path, open_in_browser=open_browser)
    return report
