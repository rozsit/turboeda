from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from ..viz import plots


def _num(value: Any) -> str:
    """Readable number: 1234567 -> 1,234,567 and 0.30000000000000004 -> 0.3"""
    if value is None:
        return "–"
    if float(value).is_integer() and abs(value) < 1e15:
        return f"{int(value):,}"
    return f"{value:,.2f}" if abs(value) >= 1000 else f"{value:.4g}"


@dataclass
class HTMLRenderer:
    """Render the EDA result dictionary to a single HTML string using Jinja2 templates."""

    def _get_template_dir(self) -> Path:
        return Path(__file__).parent / "templates"

    def render(
        self,
        result: dict[str, Any],
        df,
        max_numeric_plots: int | None = 12,
        max_categorical_plots: int | None = 12,
        theme: str = "dark",
        profile: str = "standard",
        source_name: str = "",
    ) -> str:
        env = Environment(
            loader=FileSystemLoader(str(self._get_template_dir())),
            autoescape=select_autoescape(["html", "xml"]),
            trim_blocks=True,
            lstrip_blocks=True,
        )
        env.filters["num"] = _num

        roles = result["roles"]
        numeric_cols = roles["numeric"][:max_numeric_plots]
        categorical_cols = roles["categorical"][:max_categorical_plots]
        pearson = result["correlations"]["pearson"]
        deep = profile == "deep"

        return env.get_template("base.html").render(
            theme=theme,
            profile=profile,
            source_name=source_name,
            plotly_js_url=plots.PLOTLY_JS_URL,
            summary=result["summary"],
            roles=roles,
            numeric=result["numeric"],
            categorical=result["categorical"],
            dt=result["datetime"]["columns"],
            missing_div=plots.missing_values(df, theme=theme),
            numeric_figs=plots.numeric_distributions(df, numeric_cols, theme=theme),
            categorical_figs=plots.categorical_bars(df, categorical_cols, theme=theme),
            time_figs=plots.records_over_time(df, roles["datetime"], theme=theme),
            pearson_div=plots.correlation_heatmap(pearson, theme=theme),
            spearman_div=plots.correlation_heatmap(result["correlations"]["spearman"], theme=theme),
            corr_cols=result["correlations"]["columns"],
            scatter_figs=plots.scatter_pairs(df, pearson, theme=theme) if deep else [],
            box_figs=plots.category_boxplots(df, categorical_cols, numeric_cols, theme=theme) if deep else [],
        )
