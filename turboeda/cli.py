from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

import typer

from .eda_report import AUTO, PROFILES, EDAReport

app = typer.Typer(help="Generate EDA HTML reports from CSV/XLSX files.", add_completion=False)


@app.command()
def report(
    input_path: Path = typer.Argument(..., exists=True, readable=True, help="Path to CSV/XLSX file."),
    out: Optional[Path] = typer.Option(
        None, "--out", "-o", help="Output HTML path. Default: <input_basename>_report.html next to the input file."
    ),
    sep: Optional[str] = typer.Option(None, help="CSV delimiter. Auto-detected if omitted."),
    sheet: Optional[str] = typer.Option(None, help="Excel sheet name. Default: the FIRST sheet."),
    encoding: Optional[str] = typer.Option(None, help="CSV encoding. Auto-detected if omitted."),
    sample_rows: Optional[int] = typer.Option(
        None, min=0, help="Sample size for large files, 0 = all rows. Default: 200000 (deep: all)."
    ),
    max_corr_cols: Optional[int] = typer.Option(
        None, min=0, help="Max columns in the correlation matrix. Default: 40 (deep: all)."
    ),
    max_numeric_plots: Optional[int] = typer.Option(
        None, min=0, help="Max numeric columns to plot. Default: 12 (deep: all)."
    ),
    max_categorical_plots: Optional[int] = typer.Option(
        None, min=0, help="Max categorical columns to plot. Default: 12 (deep: all)."
    ),
    theme: str = typer.Option("dark", "--theme", help="Report theme: 'dark' or 'light'."),
    open_browser: bool = typer.Option(False, "--open/--no-open", help="Open the report in the default browser."),
    profile: str = typer.Option(
        "standard", help="quick (no correlations) | standard | deep (all rows, all columns, extra charts)."
    ),
) -> None:
    """Read INPUT_PATH and write an interactive HTML EDA report."""
    if theme.lower().strip() not in ("dark", "light"):
        raise typer.BadParameter("theme must be 'dark' or 'light'")
    if profile.lower().strip() not in PROFILES:
        raise typer.BadParameter("profile must be 'quick', 'standard' or 'deep'")

    def limit(value: Optional[int]):
        return AUTO if value is None else value

    typer.echo("[turboeda] Loading data...")
    eda = EDAReport(
        input_path=str(input_path),
        sep=sep,
        sheet=sheet,
        encoding=encoding,
        sample_rows=None if sample_rows == 0 else limit(sample_rows),
        max_corr_cols=limit(max_corr_cols),
        max_numeric_plots=limit(max_numeric_plots),
        max_categorical_plots=limit(max_categorical_plots),
        theme=theme,
        profile=profile,
    )
    summary = eda.run()["summary"]
    typer.echo(f"[turboeda] Analysis done. Rows={summary['n_rows']}, Cols={summary['n_cols']}")

    out = out or eda.default_out_path
    eda.to_html(out, open_in_browser=open_browser)
    typer.echo(f"[turboeda] HTML written to: {out}")


def main() -> None:
    """Entry point. Also accepts the long form: turboeda report data.csv"""
    if len(sys.argv) > 2 and sys.argv[1] == "report" and not Path("report").is_file():
        del sys.argv[1]
    app()


if __name__ == "__main__":
    main()
