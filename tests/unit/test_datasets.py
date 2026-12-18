"""Unit tests for datasets: local CSV, Azure blob CSV and TMDL files."""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison

import io
import json
import os
import re
import uuid
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from powerbpy import dataset_csv

import pbi_checks
from conftest import read_json

CSV = "year,count,label,day\n2020,1,a,2020-01-05\n2021,2.5,b,2021-02-03\n"


@pytest.fixture
def csv_file(tmp_path):
    path = tmp_path / "things.csv"
    path.write_text(CSV, encoding="utf-8")
    return path


def table_text(dashboard, name="things"):
    return (Path(dashboard.tables_folder) / f"{name}.tmdl").read_text(encoding="utf-8")


def column_block(text, column):
    match = re.search(rf"\tcolumn '{re.escape(column)}'\n((?:\t\t.*\n|\n)*)", text)
    assert match, f"column {column!r} missing from TMDL"
    return match.group(1)


# ---------------------------------------------------------------------------
# Local CSV
# ---------------------------------------------------------------------------

def test_table_header(dashboard, csv_file):
    dataset = dashboard.add_local_csv(str(csv_file))
    first_lines = table_text(dashboard).splitlines()[:2]
    assert first_lines[0] == "table things"
    assert first_lines[1] == f"\tlineageTag: {dataset.dataset_id}"
    uuid.UUID(dataset.dataset_id)


@pytest.mark.parametrize(("column", "data_type"), [("year", "int64"), ("count", "double")])
def test_numeric_columns(dashboard, csv_file, column, data_type):
    dashboard.add_local_csv(str(csv_file))
    block = column_block(table_text(dashboard), column)
    assert f"dataType: {data_type}" in block
    # Visuals pick their own aggregation; the Best Practice Analyzer wants "none"
    assert "summarizeBy: none" in block


def test_boolean_column(dashboard, tmp_path):
    path = tmp_path / "flags.csv"
    path.write_text("flag\nTrue\nFalse\n", encoding="utf-8")
    dashboard.add_local_csv(str(path))
    assert "dataType: boolean" in column_block(table_text(dashboard, "flags"), "flag")


def test_text_column(dashboard, csv_file):
    dashboard.add_local_csv(str(csv_file))
    block = column_block(table_text(dashboard), "label")
    assert "dataType: string" in block
    assert "summarizeBy: none" in block


def test_date_column(dashboard, csv_file):
    dashboard.add_local_csv(str(csv_file))
    block = column_block(table_text(dashboard), "day")
    assert "dataType: dateTime" in block
    assert "formatString: Long Date" in block


def test_partition_reads_the_csv(dashboard, csv_file):
    dashboard.add_local_csv(str(csv_file))
    text = table_text(dashboard)
    windows_path = os.path.abspath(csv_file).replace("/", "\\")
    assert f'File.Contents("{windows_path}")' in text
    assert "Columns=4" in text
    assert "partition things = m" in text


def test_partition_reads_csv_as_utf8_by_default(dashboard, tmp_path):
    path = tmp_path / "places.csv"
    path.write_text("name,value\nFranche-Comté,1\nThüringen,2\n", encoding="utf-8")
    dataset = dashboard.add_local_csv(str(path))
    assert "Encoding=65001" in table_text(dashboard, "places")
    assert list(dataset.dataset["name"]) == ["Franche-Comté", "Thüringen"]


def test_partition_uses_the_given_encoding(dashboard, tmp_path):
    path = tmp_path / "legacy.csv"
    path.write_bytes("name,value\nFranche-Comté,1\n".encode("cp1252"))
    dataset = dashboard.add_local_csv(str(path), encoding="cp1252")
    assert "Encoding=1252" in table_text(dashboard, "legacy")
    assert dataset.dataset["name"][0] == "Franche-Comté"


def test_unknown_encoding_is_rejected(dashboard, csv_file):
    with pytest.raises(ValueError, match="encoding"):
        dashboard.add_local_csv(str(csv_file), encoding="klingon")


def test_unsupported_encoding_is_rejected(dashboard, csv_file):
    with pytest.raises(ValueError, match="can't tell Power BI"):
        dashboard.add_local_csv(str(csv_file), encoding="shift_jis")


def test_index_column_is_renamed(dashboard, tmp_path):
    path = tmp_path / "indexed.csv"
    path.write_text(",a\n0,1\n1,2\n", encoding="utf-8")
    dashboard.add_local_csv(str(path))
    assert "column 'probably_an_index_column'" in table_text(dashboard, "indexed")


def test_model_and_diagram_are_updated(dashboard, csv_file):
    dataset = dashboard.add_local_csv(str(csv_file))
    model = Path(dashboard.model_path).read_text(encoding="utf-8")
    assert "ref table things" in model
    assert json.loads(re.search(r"annotation PBI_QueryOrder = (.*)", model).group(1)) == ["things"]
    nodes = read_json(dashboard.diagram_layout_path)["diagrams"][0]["nodes"]
    assert {"nodeIndex": "things", "nodeLineageTag": dataset.dataset_id}.items() <= nodes[-1].items()


def test_two_csvs_keep_query_order(dashboard, csv_file, tmp_path):
    other = tmp_path / "other.csv"
    other.write_text("a\n1\n", encoding="utf-8")
    dashboard.add_local_csv(str(csv_file))
    dashboard.add_local_csv(str(other))
    model = Path(dashboard.model_path).read_text(encoding="utf-8")
    assert 'annotation PBI_QueryOrder = ["things", "other"]' in model


def test_column_names_with_spaces_are_quoted(dashboard, tmp_path):
    path = tmp_path / "spaced.csv"
    path.write_text("first value,second value\n1,2\n", encoding="utf-8")
    dashboard.add_local_csv(str(path))
    assert "column 'first value'" in table_text(dashboard, "spaced")
    assert pbi_checks.check_tmdl_syntax(dashboard.project_folder_path) == []


def test_column_name_with_apostrophe(dashboard, tmp_path):
    path = tmp_path / "quoted.csv"
    path.write_text("it's,b\n1,2\n", encoding="utf-8")
    dashboard.add_local_csv(str(path))
    assert pbi_checks.check_tmdl_syntax(dashboard.project_folder_path) == []


# ---------------------------------------------------------------------------
# Azure blob CSV (all Azure and keyring calls are mocked)
# ---------------------------------------------------------------------------

ACCOUNT_URL = "https://myaccount.blob.core.windows.net"


@pytest.fixture
def azure(monkeypatch):
    """Replace the Azure SDK and keyring inside powerbpy.dataset_csv."""
    client = MagicMock()
    client.return_value.download_file.side_effect = lambda: io.StringIO(CSV)
    credential = MagicMock()
    keyring = MagicMock()
    keyring.get_password.return_value = "stored-key"
    monkeypatch.setattr(dataset_csv, "DataLakeFileClient", client)
    monkeypatch.setattr(dataset_csv, "InteractiveBrowserCredential", credential)
    monkeypatch.setattr(dataset_csv, "keyring", keyring)
    return {"client": client, "credential": credential, "keyring": keyring}


def blob(dashboard, **kwargs):
    args = {"data_path": "things.csv", "account_url": ACCOUNT_URL, "blob_name": "container"}
    return dashboard.add_blob_csv(**{**args, **kwargs})


def test_blob_interactive_login(dashboard, azure):
    blob(dashboard, tenant_id="tenant")
    azure["credential"].assert_called_once_with(tenant_id="tenant")
    assert azure["client"].call_args.kwargs["account_url"] == ACCOUNT_URL
    text = table_text(dashboard)
    assert f'AzureStorage.Blobs("{ACCOUNT_URL}")' in text
    assert "Encoding=65001" in text
    assert "column 'year'" in text


def test_blob_interactive_login_needs_tenant(dashboard, azure):
    with pytest.raises(ValueError, match="tenant_id"):
        blob(dashboard)


def test_blob_sas_url_with_saved_key_raises(dashboard, azure):
    with pytest.raises(ValueError, match="sas_url"):
        blob(dashboard, sas_url="https://x", use_saved_storage_key=True)


def test_blob_saved_key(dashboard, azure):
    blob(dashboard, use_saved_storage_key=True)
    credential = azure["client"].call_args.kwargs["credential"]
    assert credential == {"account_name": "myaccount", "account_key": "stored-key"}


def test_blob_prompts_for_missing_key(dashboard, azure, monkeypatch):
    stored = {}
    azure["keyring"].get_password.side_effect = lambda *_: stored.get("key")
    azure["keyring"].set_password.side_effect = lambda _s, _u, key: stored.update(key=key)
    monkeypatch.setattr("builtins.input", lambda _prompt: "y")
    monkeypatch.setattr(dataset_csv.getpass, "getpass", lambda **_kwargs: "  new-key  ")
    blob(dashboard, use_saved_storage_key=True)
    assert stored["key"] == "new-key"


def test_blob_declined_key_raises(dashboard, azure, monkeypatch):
    azure["keyring"].get_password.return_value = None
    monkeypatch.setattr("builtins.input", lambda _prompt: "n")
    with pytest.raises(ValueError, match="requires using either"):
        blob(dashboard, use_saved_storage_key=True)


def test_blob_warns_about_hard_coded_key(dashboard, azure):
    with pytest.warns(UserWarning, match="DO NOT HARD CODE"):
        blob(dashboard, tenant_id="t", storage_account_key="secret")


def test_blob_requests_the_blob_path(dashboard, azure):
    blob(dashboard, data_path="folder/things.csv", tenant_id="t")
    assert azure["client"].call_args.kwargs["file_path"] == "folder/things.csv"


# ---------------------------------------------------------------------------
# TMDL datasets
# ---------------------------------------------------------------------------

def test_tmdl_path_and_datetable_conflict(dashboard, tmp_path):
    with pytest.raises(ValueError, match="can't be set to True"):
        dashboard.add_tmdl(data_path=str(tmp_path / "x.tmdl"), add_default_datetable=True)


def test_default_datetable_after_csv(dashboard, csv_file):
    dashboard.add_local_csv(str(csv_file))
    tmdl = dashboard.add_tmdl()
    tables = pbi_checks.parse_tmdl_tables(dashboard.project_folder_path)
    assert "DateTable" in tables
    assert tmdl.dataset_id == tables["DateTable"]["lineageTag"]


def test_default_datetable_is_referenced_by_name(dashboard, csv_file):
    dashboard.add_local_csv(str(csv_file))
    dashboard.add_tmdl()
    assert "DateTable" in pbi_checks.parse_model_refs(dashboard.project_folder_path)


def test_default_datetable_on_new_dashboard(dashboard):
    dashboard.add_tmdl()


def test_custom_tmdl_file(dashboard, csv_file, tmp_path):
    dashboard.add_local_csv(str(csv_file))
    custom = tmp_path / "custom.tmdl"
    custom.write_text(f"table custom\n\tlineageTag: {uuid.uuid4()}\n\n\tcolumn A\n"
                      f"\t\tdataType: int64\n\t\tlineageTag: {uuid.uuid4()}\n", encoding="utf-8")
    dashboard.add_tmdl(data_path=str(custom), add_default_datetable=False)
    assert custom.exists(), "the original file should not be removed"
    assert "custom" in pbi_checks.parse_model_refs(dashboard.project_folder_path)
