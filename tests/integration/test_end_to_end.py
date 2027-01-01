"""End-to-end: build the full test dashboard and check what it contains."""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison

import json
import subprocess
import sys
from pathlib import Path

import pbi_checks
from scenarios import copy_examples

REPO_ROOT = Path(__file__).resolve().parents[2]


def _pages(project):
    report, _, _ = pbi_checks.project_parts(project)
    return pbi_checks.load_json(report / "definition" / "pages" / "pages.json")


def test_full_dashboard_pages(built_scenario):
    """The five pages exist in order with the expected display names."""
    project = built_scenario("full_test_dashboard")
    pages = _pages(project)
    assert pages["pageOrder"] == ["page1", "page2", "page3", "page4", "page5"]
    report, _, _ = pbi_checks.project_parts(project)
    names = [
        pbi_checks.load_json(report / "definition" / "pages" / p / "page.json")["displayName"]
        for p in pages["pageOrder"]
    ]
    assert names == ["Bee Colonies", "Bigfoot Map", "Table Page", "Table Page 2", "Page 5?"]


def test_full_dashboard_visuals(built_scenario):
    """Each page holds the visuals the test script adds."""
    project = built_scenario("full_test_dashboard")
    by_page = {}
    for page_id, folder, visual in pbi_checks.iter_visuals(project):
        by_page.setdefault(page_id, {})[folder.name] = visual.get("visual", {}).get("visualType")

    assert by_page["page1"] == {
        "colonies_lost_by_year": "columnChart",
        "page1_explain_box": "textbox",
        "page1_move_to_page1_button": "actionButton",
        "page1_subtitle": "textbox",
        "page1_title": "textbox",
        "page2_google_button": "actionButton",
    }
    assert by_page["page2"]["bigfoots_by_county_map"] == "shapeMap"
    assert by_page["page2"]["season_slicer"] == "slicer"
    assert sum(name.startswith("bigfoots_by_county_map_legend_box") for name in by_page["page2"]) == 6
    assert by_page["page3"] == {"sales_sankey": by_page["page4"]["sales_sankey"], "sales_table": "tableEx"}
    assert by_page["page4"]["4th_page_arrow"] == "shape"
    assert by_page["page4"]["test_box"] == "textbox"
    assert by_page["page5"] == {"colonies_lost_and_added": "lineChart"}


def test_full_dashboard_backgrounds(built_scenario):
    """Every page gets the skyline background image."""
    project = built_scenario("full_test_dashboard")
    report, _, _ = pbi_checks.project_parts(project)
    for page_id in _pages(project)["pageOrder"]:
        page = pbi_checks.load_json(report / "definition" / "pages" / page_id / "page.json")
        image = page["objects"]["background"][0]["properties"]["image"]["image"]
        assert image["url"]["expr"]["ResourcePackageItem"]["ItemName"].startswith("Taipei_skyline")


def test_full_dashboard_tables(built_scenario):
    """All four tables are in the model."""
    tables = pbi_checks.parse_tmdl_tables(built_scenario("full_test_dashboard"))
    assert set(tables) == {"colony", "wa_bigfoot_by_county", "sales_final_dataset", "DateTable"}


def test_script_runs_as_a_program(tmp_path):
    """`python src/test_script_prod.py` works from a folder holding examples/data.

    The post-publish workflow runs the script this way against the PyPI build.
    """
    copy_examples(tmp_path)
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "src" / "test_script_prod.py")],
        cwd=tmp_path, capture_output=True, text=True, timeout=300, check=False,
    )
    assert result.returncode == 0, result.stderr
    pages = json.loads(
        (tmp_path / "test_dashboard" / "test_dashboard.Report" / "definition" / "pages" / "pages.json")
        .read_text(encoding="utf-8")
    )
    assert len(pages["pageOrder"]) == 5
