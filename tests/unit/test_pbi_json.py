"""Unit tests for the shared report JSON builders (powerbpy._pbi_json) and _Visual.set_object."""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument

import pytest

from powerbpy import _pbi_json as pj


@pytest.mark.parametrize(("value", "encoded"), [
    (True, "true"), (False, "false"), (12, "12D"), (0.5, "0.5D"),
    ("text", "'text'"), ("it's", "'it''s'"), ("#FFFFFF", "'#FFFFFF'"),
])
def test_encode(value, encoded):
    assert pj.encode(value) == encoded
    assert pj.literal(value) == {"expr": {"Literal": {"Value": encoded}}}


def test_whole_number_suffix():
    assert pj.literal(45, suffix="L") == {"expr": {"Literal": {"Value": "45L"}}}


def test_colors():
    assert pj.solid_color("#123456") == {"solid": {"color": {"expr": {"Literal": {"Value": "'#123456'"}}}}}
    assert pj.theme_color(3, 0.4) == {"solid": {"color": {"expr": {"ThemeDataColor": {"ColorId": 3, "Percent": 0.4}}}}}


def test_fields():
    assert pj.column("t", "c") == {"Column": {"Expression": {"SourceRef": {"Entity": "t"}}, "Property": "c"}}
    assert pj.measure("t", "m")["Measure"]["Property"] == "m"
    assert pj.aggregation("t", "c", "Average")["Aggregation"]["Function"] == 1
    assert pj.column_projection("t", "c", active=True) == {
        "field": pj.column("t", "c"), "queryRef": "t.c", "nativeQueryRef": "c", "active": True}
    assert "active" not in pj.column_projection("t", "c")


def test_object_entry_wraps_plain_values_only():
    raw = [{"textRuns": []}]
    entry = pj.object_entry({"show": True, "color": pj.solid_color("#000000"), "paragraphs": raw},
                            selector=pj.DEFAULT_SELECTOR)
    assert entry["properties"]["show"] == pj.literal(True)
    assert entry["properties"]["color"] == pj.solid_color("#000000")
    assert entry["properties"]["paragraphs"] is raw
    assert entry["selector"] == {"id": "default"}


def test_set_object_replaces_or_appends(page):
    box = page.add_text_box(text="hi", visual_id="box", height=10, width=10, x_position=0, y_position=0)
    box.set_object("labels", {"show": True})
    box.set_object("labels", {"show": False})
    assert box.visual_json["visual"]["objects"]["labels"] == [pj.object_entry({"show": False})]
    box.set_object("labels", {"fontSize": 9}, append=True)
    assert len(box.visual_json["visual"]["objects"]["labels"]) == 2
    box.set_object("visualHeader", {"show": False}, container=True)
    assert box.visual_json["visual"]["visualContainerObjects"]["visualHeader"] == [pj.object_entry({"show": False})]


def test_add_chart_chart_title_is_deprecated(data_page, visual_json):
    args = {"visual_id": "c", "data_source": "colony", "x_axis_title": "x", "y_axis_title": "y",
            "x_axis_var": "year", "y_axis_var": "colony_lost", "y_axis_var_aggregation_type": "Sum",
            "x_position": 0, "y_position": 0, "height": 100, "width": 100}
    with pytest.warns(DeprecationWarning, match="chart_title is deprecated; use visual_title"):
        data = visual_json(data_page.add_chart(**args, chart_title="Old"))
    assert data["visual"]["visualContainerObjects"]["title"][0]["properties"]["text"] == pj.literal("Old")
