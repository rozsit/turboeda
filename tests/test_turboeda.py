import re
import sys
from datetime import datetime

import numpy as np
import pandas as pd
import pytest
from typer.testing import CliRunner

from turboeda import EDAReport, eda
from turboeda import cli
from turboeda.io_loader import load_table
from turboeda.typerules import prepare_types
from turboeda.viz.plots import _box_stats


@pytest.fixture
def df():
    rng = np.random.default_rng(0)
    n = 400
    kind = rng.choice(["alma", "körte", "szilva"], n)
    size = rng.normal(10, 2, n)
    return pd.DataFrame({
        "kind": kind,
        "size": size,
        "price": size * 3 + rng.normal(0, 1, n) + (kind == "alma") * 10,
        "qty": rng.integers(1, 6, n),
        "active": rng.choice([True, False], n),
        "date": pd.date_range("2024-01-01", periods=n).strftime("%Y-%m-%d"),
        "gap": np.where(rng.random(n) < 0.3, np.nan, 1.5),
    })


def write(tmp_path, text, encoding="utf-8", name="data.csv"):
    path = tmp_path / name
    path.write_bytes(text.encode(encoding))
    return path


# ---------- reading files ----------

def test_english_csv(tmp_path):
    df = load_table(write(tmp_path, 'name,price\na,1.5\n"b, c",2.5\n'))
    assert df["price"].tolist() == [1.5, 2.5]
    assert df["name"].tolist() == ["a", "b, c"]


def test_hungarian_excel_export(tmp_path):
    text = "név;ár;súly;dátum\nőr;1,5;1,250;2024.01.02\nűr;2,5;2,125;2024.01.03\n"
    for enc in ("utf-8", "utf-8-sig", "cp1250"):
        df = load_table(write(tmp_path, text, enc))
        assert list(df.columns) == ["név", "ár", "súly", "dátum"], enc
        assert df["név"].tolist() == ["őr", "űr"], enc
        assert df["ár"].tolist() == [1.5, 2.5]
        assert df["súly"].tolist() == [1.25, 2.125]


def test_semicolon_file_with_decimal_points(tmp_path):
    df = load_table(write(tmp_path, "a;b\n1.5;x\n2.5;y\n"))
    assert df["a"].tolist() == [1.5, 2.5]


def test_late_accent_does_not_crash(tmp_path):
    df = load_table(write(tmp_path, "a,b\n" + "x,1\n" * 80_000 + "árvíztűrő,2\n"))
    assert df["a"].iloc[-1] == "árvíztűrő"


def test_thousands_separators(tmp_path):
    df = load_table(write(tmp_path, 'a,b\n"1,234.50",x\n12.00,y\n'))
    assert df["a"].tolist() == [1234.5, 12.0]
    df = load_table(write(tmp_path, "a;tel\n1 234,50;30 123 456\n12,00;30 765 432\n"))
    assert df["a"].tolist() == [1234.5, 12.0]
    assert df["tel"].tolist() == ["30 123 456", "30 765 432"]


def test_explicit_sep_wins_and_hint_line(tmp_path):
    path = write(tmp_path, "a;b\n1;2\n")
    assert load_table(path, sep=",").shape == (1, 1)
    assert load_table(write(tmp_path, "sep=;\r\na;b\r\n1;2\r\n")).shape == (1, 2)


def test_tab_and_single_column(tmp_path):
    assert load_table(write(tmp_path, "a\tb\n1\t2\n", name="d.tsv")).shape == (1, 2)
    assert load_table(write(tmp_path, "a\n1\n2\n")).shape == (2, 1)


def test_excel_sheets(tmp_path):
    path = tmp_path / "book.xlsx"
    with pd.ExcelWriter(path) as w:
        pd.DataFrame({"a": [1]}).to_excel(w, sheet_name="First", index=False)
        pd.DataFrame({"b": [1, 2]}).to_excel(w, sheet_name="Second", index=False)
    assert list(load_table(path).columns) == ["a"]
    assert list(load_table(path, sheet="Second").columns) == ["b"]


def test_bad_input(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_table(tmp_path / "nope.csv")
    with pytest.raises(ValueError, match="Unsupported"):
        load_table(write(tmp_path, "x", name="a.pdf"))


# ---------- dates ----------

def parse(values):
    df, roles, info = prepare_types(pd.DataFrame({"d": values}))
    assert roles["datetime"] == ["d"], roles
    return df["d"].tolist(), info["d"]


def test_ambiguous_date_is_american():
    values, info = parse(["03/04/2024", "05/06/2024"])
    assert values[0] == datetime(2024, 3, 4)
    assert info["ambiguous"]


def test_late_day_first_value_settles_the_order():
    values, info = parse(["03/04/2024"] * 1000 + ["25/04/2024"])
    assert values[0] == datetime(2024, 4, 3)
    assert values[-1] == datetime(2024, 4, 25)
    assert not info["ambiguous"]


@pytest.mark.parametrize("text", [
    "2024-04-03", "2024.04.03", "2024.04.03.", "2024. 04. 03.", "2024/04/03", "03.04.2024",
    "04/03/2024 00:00", "2024-04-03T00:00:00", "2024-04-03T00:00:00Z", "April 3, 2024",
])
def test_date_formats(text):
    values, _ = parse([text, None, text])
    assert values[0] == datetime(2024, 4, 3)


def test_non_dates_stay_text():
    _, roles, _ = prepare_types(pd.DataFrame({"d": ["30 123 456", "abc", "2024"]}))
    assert roles["datetime"] == []


# ---------- report ----------

def test_profiles(df):
    quick, standard, deep = (eda(df, profile=p) for p in ("quick", "standard", "deep"))
    assert quick._result["correlations"]["pearson"] is None
    assert standard._result["correlations"]["pearson"] is not None
    assert 'id="correlations"' not in quick.render()
    assert 'id="correlations"' in standard.render() and 'id="relationships"' not in standard.render()
    assert "size × price" in deep.render() and "price by kind" in deep.render()
    assert (standard.sample_rows, deep.sample_rows) == (200_000, None)
    assert eda(df, profile="deep", max_corr_cols=2).max_corr_cols == 2


def test_input_is_not_modified(df):
    before = df.copy(deep=True)
    eda(df, profile="deep").render()
    pd.testing.assert_frame_equal(df, before)


def test_notebook_view(df, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    html = eda(df)._repr_html_()
    assert html.startswith("<iframe srcdoc=")
    assert list(tmp_path.iterdir()) == []  # nothing is written unless asked


def test_report_does_not_grow_with_rows():
    def size(n):
        return len(eda(pd.DataFrame({"x": np.random.default_rng(1).normal(size=n)})).render())
    assert size(100_000) < size(1_000) * 1.6


def test_boxplot_has_points_without_outliers():
    # Plotly silently draws nothing if a box has no points
    assert _box_stats(pd.Series([1.0, 2.0, 3.0]))["points"] == [1.0, 3.0]
    assert _box_stats(pd.Series([1.0, 2.0, 3.0, 99.0]))["points"][-1] == 99.0


def test_sampling_is_disclosed(df):
    report = eda(df, sample_rows=100)
    assert report._result["summary"]["n_rows"] == 100
    assert "100 rows out of 400" in report.render()


def test_old_api_still_works(df, tmp_path):
    path = tmp_path / "in.csv"
    df.to_csv(path, index=False)
    report = EDAReport(input_path=str(path), sep=",", sheet=None, sample_rows=None, max_corr_cols=100_000,
                       max_numeric_plots=10_000, max_categorical_plots=10_000, theme="light",
                       auto_save_and_open=False, out_path=None, open_target="tab")
    result = report.run()
    assert set(result) == {"summary", "roles", "numeric", "categorical", "datetime", "correlations"}
    report.to_html(str(tmp_path / "out.html"), open_in_browser=False)
    assert "theme-light" in (tmp_path / "out.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("frame", [
    pd.DataFrame({"a": []}),
    pd.DataFrame(),
    pd.DataFrame({"a": [None, None], "b": [np.nan, np.nan]}),
    pd.DataFrame({"a": [1.0, np.inf, -np.inf, 2.0], "b": [5, 5, 5, 5]}),
    pd.DataFrame({"a": [1e300, 1.0], "b": [1e-300, 2e-300]}),
    pd.DataFrame({"a": [[1], [2]], "b": [{"x": 1}, None]}),
    pd.DataFrame([[1, 2], [3, 4]], columns=["x", "x"]),
    pd.DataFrame({("a", 1): [1, 2], ("a", 2): [3, 4]}),
    pd.DataFrame({0: pd.array([1, None, 3], dtype="Int64"), 1: pd.Categorical(["a", "b", "a"])}),
    pd.DataFrame({"t": pd.date_range("2024-01-01", periods=30, freq="D", tz="Europe/Budapest")}),
    pd.DataFrame({"t": pd.to_timedelta([1, 2], unit="D"), "u": ["2024-01-01 10:00", "2024-01-01 12:00"]}),
    pd.DataFrame({"<script>alert(1)</script>": ["</script><b>x", "y"] * 10, "n": range(20)}),
])
def test_odd_frames(frame):
    html = eda(frame, profile="deep").render()
    assert "<script>alert" not in html
    assert "</html>" in html


# ---------- command line ----------

def test_cli_short_and_long_form(df, tmp_path, monkeypatch):
    path = tmp_path / "in.csv"
    df.to_csv(path, index=False)
    for args in ([str(path)], ["report", str(path)]):
        out = tmp_path / "in_report.html"
        out.unlink(missing_ok=True)
        monkeypatch.setattr(sys, "argv", ["turboeda", *args])
        with pytest.raises(SystemExit) as e:
            cli.main()
        assert e.value.code == 0
        assert out.exists()


def test_cli_keeps_every_option():
    text = re.sub(r"\x1b\[[0-9;]*m", "", CliRunner().invoke(cli.app, ["--help"], env={"COLUMNS": "200"}).output)
    for opt in ("--out", "--sep", "--sheet", "--sample-rows", "--max-corr-cols", "--max-numeric-plots",
                "--max-categorical-plots", "--theme", "--open", "--no-open", "--profile"):
        assert opt in text


def test_cli_rejects_bad_values(tmp_path):
    path = write(tmp_path, "a,b\n1,2\n")
    assert CliRunner().invoke(cli.app, [str(path), "--profile", "x"]).exit_code != 0
    assert CliRunner().invoke(cli.app, [str(path), "--theme", "x"]).exit_code != 0
