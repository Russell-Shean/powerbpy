"""Error checks and rarely used options that no other test reached (the last 2% of coverage).

Each test names the code it covers. Network, Desktop and typed input are faked.
"""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument

import io
import json
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pandas as pd
import pytest

from powerbpy import dashboard as dashboard_module
from powerbpy import dataset_csv

pytestmark = pytest.mark.unit

CSV = "year,count\n2020,1\n2021,2\n"


# --- data_set.py: a column type powerbpy can't model -------------------------

def test_unsupported_column_type_raises(dashboard, tmp_path, monkeypatch):
    # pandas.read_csv never returns durations; this safety net needs a fake reader.
    path = tmp_path / "durations.csv"
    path.write_text("a\n1\n", encoding="utf-8")
    monkeypatch.setattr(pd, "read_csv", lambda *a, **k: pd.DataFrame({"wait": pd.to_timedelta([1, 2], unit="s")}))
    with pytest.raises(ValueError, match="data type powerbpy can't add"):
        dashboard.add_local_csv(str(path))


# --- dataset_tmdl.py: bad TMDL input ----------------------------------------

def test_add_tmdl_needs_a_path_or_the_default_table(dashboard):
    with pytest.raises(ValueError, match="Provide a data_path"):
        dashboard.add_tmdl(add_default_datetable=False)


@pytest.mark.parametrize(("content", "message"), [
    ("column x\n\tdataType: int64\n", "doesn't start with a 'table <name>' line"),
    ("table T\n\tcolumn x\n\t\tlineageTag: abc\n", "has no lineageTag for table 'T'"),
])
def test_add_tmdl_rejects_files_that_are_not_tables(dashboard, tmp_path, content, message):
    path = tmp_path / "bad.tmdl"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        dashboard.add_tmdl(data_path=str(path), add_default_datetable=False)


# --- table.py: column_widths for a column that isn't in the table ------------

def test_column_widths_must_name_table_columns(data_page):
    with pytest.raises(ValueError, match="not in variables"):
        data_page.add_table(visual_id="t", data_source="sales_final_dataset", variables=["Name"],
                            x_position=0, y_position=0, height=100, width=100, column_widths={"Other": 50})


# --- dataset_csv.py: Azure blob options --------------------------------------

@pytest.fixture
def azure(monkeypatch):
    client = MagicMock()
    client.return_value.download_file.side_effect = lambda: io.StringIO(CSV)
    keyring = MagicMock()
    monkeypatch.setattr(dataset_csv, "DataLakeFileClient", client)
    monkeypatch.setattr(dataset_csv, "InteractiveBrowserCredential", MagicMock())
    monkeypatch.setattr(dataset_csv, "keyring", keyring)
    return {"client": client, "keyring": keyring}


def blob(dashboard, **kwargs):
    return dashboard.add_blob_csv(data_path="things.csv", account_url="https://acct.blob.core.windows.net",
                                  blob_name="container", **kwargs)


def test_blob_sas_url_reads_the_url(dashboard, azure, monkeypatch):
    read = []
    real_read_csv = pd.read_csv
    monkeypatch.setattr(pd, "read_csv", lambda source, *a, **k: read.append(source) or real_read_csv(io.StringIO(CSV)))
    blob(dashboard, sas_url="https://acct.blob.core.windows.net/container/things.csv?sig=x")
    assert read == ["https://acct.blob.core.windows.net/container/things.csv?sig=x"]
    azure["client"].assert_not_called()


def test_blob_key_prompt_repeats_until_y_or_n(dashboard, azure, monkeypatch):
    azure["keyring"].get_password.return_value = None
    answers = iter(["maybe", "n"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))
    with pytest.raises(ValueError, match="requires using either"):
        blob(dashboard, use_saved_storage_key=True)
    assert next(answers, "used up") == "used up"


def test_blob_hard_coded_key_without_warnings(dashboard, azure, recwarn):
    blob(dashboard, tenant_id="t", storage_account_key="secret", warnings=False)
    assert not [w for w in recwarn if "HARD CODE" in str(w.message)]


# --- dashboard.py: measures list options --------------------------------------

MEASURES = '''table Sales
\tlineageTag: t1

\t/// Total of all sales
\tmeasure Total = SUM(Sales[x])
\t\tlineageTag: m1
'''


@pytest.fixture
def measures_dashboard(dashboard):
    tables = Path(dashboard.tables_folder)
    tables.mkdir(parents=True, exist_ok=True)
    (tables / "Sales.tmdl").write_text(MEASURES, encoding="utf-8")
    (tables / "notes.txt").write_text("not a table", encoding="utf-8")
    return dashboard


def test_measures_list_reads_descriptions_and_skips_other_files(measures_dashboard):
    df = measures_dashboard.get_measures_list()
    assert df.to_dict("records") == [{"name": "Total", "expression": "SUM(Sales[x])", "table": "Sales",
                                      "description": "Total of all sales"}]


def test_measures_list_xlsx_export(measures_dashboard, tmp_path, capsys):
    pytest.importorskip("openpyxl")
    measures_dashboard.get_measures_list(export_type="xlsx", output_file_path=f"{tmp_path}{os.sep}")
    assert (tmp_path / "test_dashboard - measures.xlsx").exists()
    assert "Export to .xlsx finished" in capsys.readouterr().out


def test_measures_list_xlsx_without_openpyxl(measures_dashboard, tmp_path, monkeypatch):
    def no_openpyxl(*args, **kwargs):
        raise ImportError("No module named 'openpyxl'")
    monkeypatch.setattr(pd.DataFrame, "to_excel", no_openpyxl)
    with pytest.raises(ImportError, match=r"powerbpy\[excel\]"):
        measures_dashboard.get_measures_list(export_type="xlsx", output_file_path=f"{tmp_path}{os.sep}")


def test_measures_list_markdown_without_tabulate(measures_dashboard, monkeypatch, capsys):
    def no_tabulate(*args, **kwargs):
        raise ImportError("No module named 'tabulate'")
    monkeypatch.setattr(pd.DataFrame, "to_markdown", no_tabulate)
    measures_dashboard.get_measures_list(export_type="markdown")
    out = capsys.readouterr().out
    assert "SUM(Sales[x])" in out and "Install tabulate" in out


def test_measures_list_unknown_export_type_only_returns(measures_dashboard, capsys):
    assert len(measures_dashboard.get_measures_list(export_type="pdf")) == 1
    assert "finished" not in capsys.readouterr().out


# --- dashboard.py: PowerShell outside its usual folder --------------------------

def test_refresh_falls_back_to_powershell_on_path(dashboard, tmp_path, monkeypatch):
    exe = tmp_path / "PBIDesktop.exe"
    exe.write_bytes(b"")
    calls = []

    def fake_run(args, **kwargs):
        calls.append(args)
        pbip = Path(args[args.index("-PbipPath") + 1])
        cache = pbip.parent / f"{pbip.stem}.SemanticModel" / ".pbi" / "cache.abf"
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(b"cache")
        return dashboard_module.subprocess.CompletedProcess(args, 0, stdout="ok", stderr="")

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("SystemRoot", str(tmp_path / "no-windows-here"))
    monkeypatch.setattr(dashboard_module.subprocess, "run", fake_run)
    dashboard.refresh_with_desktop(pbi_desktop_path=str(exe))
    assert calls[0][0] == "powershell.exe"


# --- dashboard.py: report.json without a RegisteredResources package -----------

def test_background_image_adds_the_resource_package_if_missing(page, examples_data):
    report_path = Path(page.dashboard.report_json_path)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["resourcePackages"] = [p for p in report["resourcePackages"] if p["name"] != "RegisteredResources"]
    report_path.write_text(json.dumps(report), encoding="utf-8")

    page.add_background_image(str(examples_data / "Taipei_skyline_at_sunset_20150607.jpg"))
    packages = json.loads(report_path.read_text(encoding="utf-8"))["resourcePackages"]
    registered = [p for p in packages if p["name"] == "RegisteredResources"]
    assert registered[0]["items"] == [{"name": "Taipei_skyline_at_sunset_20150607.jpg",
                                       "path": "Taipei_skyline_at_sunset_20150607.jpg", "type": "Image"}]
