# Changelog
All notable changes to this project will be documented in this file.

## [1.0.1] - 2026-12-27
### Added
- Python 3.14 and 3.15 are now tested and listed as supported.

## [1.0.0] - 2026-12-27
### Added
- `eda()`: one call for a CSV/Excel file or a pandas DataFrame. In Jupyter the report appears under the cell.
- New charts: missing values, box plots and records over time; in the `deep` profile also scatter plots of the
  strongest correlations and box plots by category.
- Automatic detection of the CSV delimiter, decimal comma and thousands separators. English conventions win when in doubt.
- `--encoding` option, TSV files, and a note in the report when only a sample was analyzed.

### Changed
- `--profile` now works: `quick` skips correlations, `deep` uses all rows and columns.
- Ambiguous dates such as `03/04/2024` are read month first, unless the column shows that the day comes first.
- `--sep` defaults to auto-detection instead of a comma.
- Charts hold aggregated data, so the report no longer grows with the number of rows.
- Boolean columns are treated as categorical, and numbers keep full precision (no downcasting).
- Python 3.10 or later is required.
- Releases are published only if the tests pass.

### Fixed
- Crash on CSV files whose first accented character comes late in the file.
- Semicolon separated files were silently read as a single column.
- `turboeda report data.csv` failed with an error.
- The Datetime section of the report was empty.

## [0.2.3] - 2025-09-19
- Added Python version classifiers.

## [0.2.2] - 2025-09-19
- README: fixed CLI examples.

## [0.2.1] - 2025-09-19
- Trusted Publishing workflow to PyPI, CI workflow, README updates.
