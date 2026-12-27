# turboeda
[![PyPI version](https://img.shields.io/pypi/v/turboeda.svg)](https://pypi.org/project/turboeda/)
[![Python versions](https://img.shields.io/pypi/pyversions/turboeda.svg)](https://pypi.org/project/turboeda/)

Exploratory data analysis in one command. Give **turboeda** a CSV file, an Excel file or a pandas DataFrame and get
an interactive HTML report with Plotly charts.

```bash
pip install turboeda
```

## Jupyter

```python
from turboeda import eda

eda("data.csv")      # or eda("data.xlsx", sheet="Sheet1"), or eda(df)
```

The report appears under the cell. No file is written unless you ask for one:

```python
eda("data.csv", "report.html")          # also save it
eda("data.csv", open_browser=True)      # save it and open it in the browser
```

`eda()` must be the last line of the cell to be displayed; otherwise use `display(eda(...))`.
If the report is blank after reopening a saved notebook, run the cell again or trust the notebook.

## Command line

```bash
turboeda data.csv --open
```

Without `-o`, the report is saved next to the input file as `<input_basename>_report.html`.

## Options

| Command line | Python | Default | Meaning |
|---|---|---|---|
| `-o`, `--out` | `out_path` | see above | output file |
| `--open` / `--no-open` | `open_browser` | off | open the report in the browser |
| `--profile` | `profile` | `standard` | `quick`, `standard` or `deep`, see below |
| `--theme` | `theme` | `dark` | `dark` or `light` |
| `--sheet` | `sheet` | first sheet | Excel sheet |
| `--sep` | `sep` | auto | CSV delimiter |
| `--encoding` | `encoding` | auto | CSV encoding |
| `--sample-rows` | `sample_rows` | 200000 | random sample for large files; `0` (`None` in Python) = all rows |
| `--max-corr-cols` | `max_corr_cols` | 40 | columns in the correlation matrix |
| `--max-numeric-plots` | `max_numeric_plots` | 12 | numeric columns with charts |
| `--max-categorical-plots` | `max_categorical_plots` | 12 | categorical columns with charts |
| | `height` | 800 | height of the notebook view in pixels |

## Profiles

| | `quick` | `standard` | `deep` |
|---|:-:|:-:|:-:|
| Summary, missing values, histograms, box plots, categories, records over time | ✓ | ✓ | ✓ |
| Correlations (Pearson, Spearman) | | ✓ | ✓ |
| Scatter plots of the strongest correlations, box plots by category | | | ✓ |
| Rows and columns | limited | limited | all |

A limit you set yourself always wins over the profile.

## How files are read

- The delimiter, encoding and decimal mark of CSV files are detected automatically. English conventions (comma
  delimiter, decimal point) are used unless the file clearly differs, such as `1,5;2,5`.
- `03/04/2024` is read as March 4. If another value in the column, such as `25/04/2024`, shows that the day comes
  first, the whole column is read that way. The report shows the format that was used.
- The charts load Plotly from a CDN, so viewing the report needs an internet connection.

## Class interface

`EDAReport` works as before:

```python
from turboeda import EDAReport

report = EDAReport(input_path="data.csv", theme="light")
results = report.run()                  # dictionary with all the statistics
report.to_html("report.html", open_in_browser=True)
```

## Development

```bash
pip install -e ".[test]"
python -m pytest
```

## License

MIT, see [LICENSE](LICENSE).
