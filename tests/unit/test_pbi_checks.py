"""Tests for the checks in tests/pbi_checks.py.

Each test breaks a valid dashboard on purpose and confirms the matching
check notices. Without these, a buggy check could pass everything.
"""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison

import json
import shutil
import uuid
from pathlib import Path

import pytest

import pbi_checks


@pytest.fixture
def project(dashboard, examples_data):
    """A small, valid dashboard: two pages, a chart, a nav button, an image."""
    dashboard.add_local_csv(data_path=str(examples_data / "colony.csv"))
    page1 = dashboard.new_page("One")
    dashboard.new_page("Two")
    page1.add_chart(visual_id="chart", chart_type="columnChart", data_source="colony",
                    visual_title="t", x_axis_title="x", y_axis_title="y", x_axis_var="year",
                    y_axis_var="colony_lost", y_axis_var_aggregation_type="Sum",
                    x_position=0, y_position=0, height=100, width=100)
    page1.add_button(label="Go", visual_id="go", height=40, width=100, x_position=0,
                     y_position=200, page_navigation_link="page2")
    page1.add_background_image(str(examples_data / "Taipei_skyline_at_sunset_20150607.jpg"))
    return dashboard


def _edit_json(path, change):
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")


def _visual(project, page_id, visual_id):
    return Path(project.pages_folder) / page_id / "visuals" / visual_id / "visual.json"


def _root(project):
    return project.project_folder_path


@pytest.mark.parametrize(
    "check",
    ["json_schemas", "model_best_practices", "logical_ids", "literals", "project_paths", "pages", "visual_names", "field_references",
     "resources", "navigation", "visual_bounds", "group_children", "tmdl_syntax", "diagram_layout"],
)
def test_valid_project_passes(project, check):
    """Sanity check: the untouched fixture passes every check."""
    assert pbi_checks.ALL_CHECKS[check](_root(project)) == []


def test_schema_check_catches_bad_type(project):
    _edit_json(_visual(project, "page1", "chart"), lambda d: d["position"].update(x="ten"))
    assert pbi_checks.check_json_schemas(_root(project))


def test_schema_check_reports_uncached_schema(project):
    _edit_json(_visual(project, "page1", "chart"),
               lambda d: d.update({"$schema": d["$schema"].replace("1.3.0", "9.9.9")}))
    assert "not cached" in pbi_checks.check_json_schemas(_root(project))[0]


def test_literal_check_catches_unescaped_quote(project):
    _edit_json(_visual(project, "page1", "go"),
               lambda d: d["visual"]["visualContainerObjects"]["general"][0]["properties"]["altText"]
               ["expr"]["Literal"].update(Value="'It's broken'"))
    assert pbi_checks.check_literals(_root(project))


def test_page_check_catches_missing_folder(project):
    shutil.rmtree(f"{project.pages_folder}/page2")
    problems = pbi_checks.check_pages(_root(project))
    assert any("page2" in p for p in problems)


def test_page_check_catches_bad_active_page(project):
    _edit_json(Path(project.pages_file_path),
               lambda d: d.update(activePageName="page9"))
    assert pbi_checks.check_pages(_root(project))


def test_visual_name_check(project):
    _edit_json(_visual(project, "page1", "chart"), lambda d: d.update(name="other"))
    assert pbi_checks.check_visual_names(_root(project))


def test_field_reference_check_catches_missing_column(project):
    _edit_json(_visual(project, "page1", "chart"),
               lambda d: d["visual"]["query"]["queryState"]["Category"]["projections"][0]["field"]
               ["Column"].update(Property="no_such_column"))
    problems = pbi_checks.check_field_references(_root(project))
    assert any("no_such_column" in p for p in problems)


def test_field_reference_check_catches_missing_table(project):
    _edit_json(_visual(project, "page1", "chart"),
               lambda d: d["visual"]["query"]["queryState"]["Category"]["projections"][0]["field"]
               ["Column"]["Expression"]["SourceRef"].update(Entity="nope"))
    assert any("'nope'" in p for p in pbi_checks.check_field_references(_root(project)))


def test_resource_check_catches_missing_file(project):
    for image in Path(project.registered_resources_folder).iterdir():
        image.unlink()
    assert pbi_checks.check_resources(_root(project))


def test_navigation_check(project):
    shutil.rmtree(f"{project.pages_folder}/page2")
    _edit_json(Path(project.pages_file_path),
               lambda d: d.update(pageOrder=["page1"]))
    assert pbi_checks.check_navigation(_root(project))


def test_bounds_check(project):
    _edit_json(_visual(project, "page1", "chart"), lambda d: d["position"].update(x=1250))
    assert pbi_checks.check_visual_bounds(_root(project))


def test_group_check(project):
    _edit_json(_visual(project, "page1", "chart"), lambda d: d.update(parentGroupName="ghost"))
    assert pbi_checks.check_group_children(_root(project))


def test_model_ref_check(project):
    with open(project.model_path, "a", encoding="utf-8") as file:
        file.write("\n\nref table ghost\n")
    assert any("ghost" in p for p in pbi_checks.check_model_refs(_root(project)))


def test_diagram_layout_check(project):
    _edit_json(Path(project.diagram_layout_path),
               lambda d: d["diagrams"][0]["nodes"][0].update(nodeLineageTag=str(uuid.uuid4())))
    assert pbi_checks.check_diagram_layout(_root(project))


def test_tmdl_check_catches_spaces_and_bad_tags(project, tmp_path):
    table = Path(project.tables_folder) / "colony.tmdl"
    text = table.read_text(encoding="utf-8")
    text = text.replace("\tcolumn", "    column", 1)
    table.write_text(text + "\tcolumn bad name\n\t\tlineageTag: not-a-uuid\n", encoding="utf-8")
    problems = "\n".join(pbi_checks.check_tmdl_syntax(_root(project)))
    assert "spaces" in problems
    assert "must be quoted" in problems
    assert "not a UUID" in problems


def test_logical_id_check(project):
    platform = Path(project.platform_file_path)
    model_platform = Path(project.sm_platform_file_path)
    shared = json.loads(platform.read_text(encoding="utf-8"))["config"]["logicalId"]
    _edit_json(model_platform, lambda d: d["config"].update(logicalId=shared))
    assert any("same logicalId" in p for p in pbi_checks.check_logical_ids(_root(project)))


def test_project_path_check(project):
    _edit_json(Path(project.pbir_file_path),
               lambda d: d["datasetReference"]["byPath"].update(path="../elsewhere.SemanticModel"))
    assert pbi_checks.check_project_paths(_root(project))


def test_model_best_practice_check(project):
    table = Path(project.tables_folder) / "colony.tmdl"
    text = table.read_text(encoding="utf-8")
    table.write_text(text.replace("summarizeBy: none", "summarizeBy: sum", 1)
                     + "\tmeasure Total = 1\n\t\tlineageTag: " + str(uuid.uuid4()) + "\n",
                     encoding="utf-8")
    problems = "\n".join(pbi_checks.check_model_best_practices(project.project_folder_path))
    assert "summarizes by sum" in problems
    assert "measure 'Total' has no formatString" in problems


def test_resource_check_catches_duplicates(project):
    report = Path(project.report_json_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    package = next(p for p in data["resourcePackages"] if p["name"] == "RegisteredResources")
    package["items"].append(dict(package["items"][0]))
    report.write_text(json.dumps(data), encoding="utf-8")
    assert any("more than once" in p for p in pbi_checks.check_resources(project.project_folder_path))
