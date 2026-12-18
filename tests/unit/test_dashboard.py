"""Unit tests for powerbpy.dashboard.Dashboard."""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison

import importlib.util
import json
import os
import uuid
from pathlib import Path

import pytest

from powerbpy import Dashboard

import known_bugs
from conftest import read_json

# ---------------------------------------------------------------------------
# create()
# ---------------------------------------------------------------------------


def test_create_requires_existing_parent(tmp_path):
    with pytest.raises(ValueError, match="parent directory doesn't exist"):
        Dashboard.create(str(tmp_path / "missing" / "dash"))


def test_create_refuses_existing_folder(tmp_path):
    (tmp_path / "dash").mkdir()
    with pytest.raises(ValueError, match="already exists"):
        Dashboard.create(str(tmp_path / "dash"))


def test_create_builds_project_layout(dashboard):
    root = Path(dashboard.project_folder_path)
    assert (root / "test_dashboard.pbip").is_file()
    assert (root / "test_dashboard.Report" / "definition" / "report.json").is_file()
    assert (root / "test_dashboard.SemanticModel" / "definition" / "model.tmdl").is_file()
    assert not list(root.glob("blank_template*"))


def test_create_removes_template_page(dashboard):
    assert [p.name for p in Path(dashboard.pages_folder).iterdir() if p.is_dir()] == []


def test_create_points_pbip_at_report(dashboard):
    pbip = read_json(dashboard.pbip_file_path)
    assert pbip["artifacts"][0]["report"]["path"] == "test_dashboard.Report"


def test_create_points_pbir_at_model(dashboard):
    pbir = read_json(dashboard.pbir_file_path)
    assert pbir["datasetReference"]["byPath"]["path"] == "../test_dashboard.SemanticModel"


def test_create_resets_pages_json(dashboard):
    pages = read_json(dashboard.pages_file_path)
    assert pages["pageOrder"] == []
    assert pages["activePageName"] == "page1"


def test_create_sets_report_display_name(dashboard):
    assert read_json(dashboard.platform_file_path)["metadata"]["displayName"] == "test_dashboard"


def test_logical_ids_are_distinct_uuids(dashboard):
    assert uuid.UUID(dashboard.report_logical_id) != uuid.UUID(dashboard.sm_logical_id)


@known_bugs.xfail(known_bugs.SM_PLATFORM)
def test_report_platform_gets_report_logical_id(dashboard):
    assert read_json(dashboard.platform_file_path)["config"]["logicalId"] == dashboard.report_logical_id


@known_bugs.xfail(known_bugs.SM_PLATFORM)
def test_model_platform_gets_model_id_and_name(dashboard):
    platform = read_json(dashboard.sm_platform_file_path)
    assert platform["config"]["logicalId"] == dashboard.sm_logical_id
    assert platform["metadata"]["displayName"] == "test_dashboard"


def test_create_makes_relative_paths_absolute(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    dash = Dashboard.create("relative_dash")
    assert os.path.isabs(dash.project_folder_path)
    assert dash.report_name == "relative_dash"


# ---------------------------------------------------------------------------
# load()
# ---------------------------------------------------------------------------


def test_load_existing_dashboard(dashboard):
    loaded = Dashboard.load(dashboard.project_folder_path)
    assert loaded.report_name == dashboard.report_name


def test_load_missing_folder_raises(tmp_path):
    with pytest.raises(ValueError, match="path doesn't exist"):
        Dashboard.load(str(tmp_path / "nothing"))


def test_load_folder_without_pbip_raises(dashboard):
    os.remove(dashboard.pbip_file_path)
    with pytest.raises(ValueError, match="path doesn't exist"):
        Dashboard.load(dashboard.project_folder_path)


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------


def test_new_page_ids_count_up(dashboard):
    ids = [dashboard.new_page(f"P{i}").page_id for i in range(3)]
    assert ids == ["page1", "page2", "page3"]
    assert dashboard.list_pages() == ids


def test_new_page_writes_page_json(dashboard, page_json):
    page = dashboard.new_page("My Page", display_option="FitToWidth")
    data = page_json(page)
    assert data["name"] == "page1"
    assert data["displayName"] == "My Page"
    assert data["displayOption"] == "FitToWidth"
    assert (data["width"], data["height"]) == (1280, 720)
    assert data["$schema"].endswith("/page/1.2.0/schema.json")


def test_new_page_without_title_has_no_visuals(dashboard):
    page = dashboard.new_page("Blank")
    assert not os.path.exists(page.visuals_folder)


def test_new_page_title_and_subtitle(dashboard):
    page = dashboard.new_page("P", title="Big title", subtitle="Small subtitle")
    title = read_json(Path(page.visuals_folder) / "page1_title" / "visual.json")
    subtitle = read_json(Path(page.visuals_folder) / "page1_subtitle" / "visual.json")
    title_run = title["visual"]["objects"]["general"][0]["properties"]["paragraphs"][0]["textRuns"][0]
    subtitle_run = subtitle["visual"]["objects"]["general"][0]["properties"]["paragraphs"][0]["textRuns"][0]
    assert title_run["value"] == "Big title"
    assert subtitle_run["value"] == "Small subtitle"
    assert subtitle_run["textStyle"]["fontSize"] == "14pt"


def test_new_page_is_tracked(dashboard):
    page = dashboard.new_page("P")
    assert dashboard.pages == [page]


def test_new_page_after_reload_continues_numbering(dashboard):
    dashboard.new_page("First")
    reloaded = Dashboard.load(dashboard.project_folder_path)
    assert reloaded.new_page("Second").page_id == "page2"


def test_load_page_returns_existing_page(dashboard):
    dashboard.new_page("First")
    page = Dashboard.load(dashboard.project_folder_path).load_page("page1")
    assert page.page_id == "page1"
    assert Path(page.page_json_path).is_file()


@known_bugs.xfail(known_bugs.LOAD_MISSING_PAGE)
def test_load_page_rejects_unknown_page(dashboard):
    with pytest.raises(ValueError):
        dashboard.load_page("page99")


# ---------------------------------------------------------------------------
# Datasets and measures
# ---------------------------------------------------------------------------


def test_add_local_csv_is_tracked(dashboard, examples_data):
    dataset = dashboard.add_local_csv(data_path=str(examples_data / "colony.csv"))
    assert dashboard.datasets == [dataset]
    assert dataset.dataset_name == "colony"


def test_add_tmdl_is_tracked(data_dashboard):
    tmdl = data_dashboard.add_tmdl()
    assert tmdl in data_dashboard.datasets


@known_bugs.xfail(known_bugs.MEASURES_WITHOUT_TABLES)
def test_measures_list_without_tables(dashboard, capsys):
    dashboard.get_measures_list()
    assert "Measures not found" in capsys.readouterr().out


def test_measures_list_reports_none(data_dashboard, capsys):
    data_dashboard.get_measures_list()
    assert "Measures not found" in capsys.readouterr().out


def _add_percentile_map(dashboard, examples_data):
    dashboard.new_page("Map").add_shape_map(
        visual_id="map", data_source="wa_bigfoot_by_county",
        shape_file_path=str(examples_data / "2019_53_WA_Counties9467365124727016.json"),
        map_title="m", location_var="county", color_var="count",
        color_palette=["#111111", "#222222"], percentile_bin_breaks=[0, 0.5, 1],
        filtering_var="season", height=300, width=400, x_position=0, y_position=0,
        add_legend=False,
    )


def test_measures_list_csv_export(data_dashboard, examples_data, tmp_path):
    _add_percentile_map(data_dashboard, examples_data)
    data_dashboard.get_measures_list(export_type="csv", output_file_path=f"{tmp_path}{os.sep}")
    exported = (tmp_path / "test_dashboard - measures.csv").read_text(encoding="utf-8")
    assert "Bin Assignment Measure" in exported
    assert "wa_bigfoot_by_county" in exported


@known_bugs.xfail(known_bugs.MEASURES_NEED_FORMAT_STRING)
def test_measures_list_includes_every_measure(data_dashboard, examples_data, tmp_path):
    _add_percentile_map(data_dashboard, examples_data)
    data_dashboard.get_measures_list(export_type="csv", output_file_path=f"{tmp_path}{os.sep}")
    exported = (tmp_path / "test_dashboard - measures.csv").read_text(encoding="utf-8")
    for name in ("Measure Value", "Bin 1 Range", "Empty Bin", "50 percentile"):
        assert name in exported


@known_bugs.xfail(known_bugs.MARKDOWN_NEEDS_TABULATE,
                  condition=importlib.util.find_spec("tabulate") is None)
def test_measures_list_markdown(data_dashboard, examples_data, capsys):
    _add_percentile_map(data_dashboard, examples_data)
    data_dashboard.get_measures_list(export_type="markdown")
    assert "Bin Assignment Measure" in capsys.readouterr().out


def test_pages_json_is_valid_json_after_many_pages(dashboard):
    for i in range(15):
        dashboard.new_page(f"P{i}")
    assert len(json.loads(Path(dashboard.pages_file_path).read_text(encoding="utf-8"))["pageOrder"]) == 15
