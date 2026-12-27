"""turboeda: One-command EDA report generator."""

from importlib.metadata import version

from .eda_report import EDAReport, eda

__version__ = version("turboeda")

__all__ = ["EDAReport", "eda", "__version__"]
