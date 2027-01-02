"""Column and bar charts, checked against Power BI Desktop recordings.

tools/pbipgen/recordings/column_chart holds what Desktop saved (see its
session.json): step 03 added a Clustered column chart with Name on the X-axis
and Sales First 180 Days on the Y-axis, which Desktop summarised with Count;
step 05 changed it to a Stacked column chart, step 07 set Space between
categories to 66%, step 09 set the Y-axis decimal places to 2, and step 11 changed
the type to 100% stacked bar chart, step 13 to 100% stacked column chart and
step 15 to clustered bar chart.
"""

# pylint: disable=missing-function-docstring

import json
from pathlib import Path

import pytest

from powerbpy.page import BAR_CHART_TYPES, COLUMN_CHART_TYPES
from tools.pbipgen.diff import apply_patch

pytestmark = pytest.mark.unit

RECORDINGS = Path(__file__).resolve().parents[2] / "tools" / "pbipgen" / "recordings" / "column_chart"
ARGS = {"visual_id": "cc", "data_source": "sales_final_dataset", "x_axis_var": "Name",
        "y_axis_var": "Sales First 180 Days", "x_position": 10, "y_position": 0, "height": 280, "width": 280}


def desktop_visual(*steps):
    """Desktop's visual.json after the given steps, rebuilt from the committed patches."""
    document = {}
    for step in steps:
        patch = json.loads((RECORDINGS / step / "changes.patch.json").read_text(encoding="utf-8"))
        (operations,) = [ops for path, ops in patch.items() if path.endswith("visual.json")]
        document = apply_patch(document, operations)
    return document


def test_clustered_column_chart_matches_desktop(data_page, visual_json):
    theirs = desktop_visual("03-add-clustered-column-chart")["visual"]
    chart = data_page.add_column_chart(**ARGS, y_axis_var_aggregation_type="Count")
    ours = visual_json(chart)["visual"]
    assert ours["visualType"] == theirs["visualType"] == "clusteredColumnChart"
    assert ours["query"] == theirs["query"]
    assert chart in data_page.visuals


def test_axis_titles_default_to_the_column_names(data_page, visual_json):
    objects = visual_json(data_page.add_column_chart(**ARGS))["visual"]["objects"]
    assert objects["categoryAxis"][0]["properties"]["titleText"]["expr"]["Literal"]["Value"] == "'Name'"
    assert objects["valueAxis"][0]["properties"]["titleText"]["expr"]["Literal"]["Value"] == "'Sales First 180 Days'"


@pytest.mark.parametrize(("method", "types"), [("add_column_chart", COLUMN_CHART_TYPES),
                                               ("add_bar_chart", BAR_CHART_TYPES)])
def test_layouts_pick_the_visual_type(data_page, visual_json, method, types):
    for index, (layout, visual_type) in enumerate(types.items()):
        chart = getattr(data_page, method)(**{**ARGS, "visual_id": f"c{index}"}, layout=layout)
        assert visual_json(chart)["visual"]["visualType"] == visual_type
    assert types["stacked"] in ("columnChart", "barChart")  # Power BI's plain names are the stacked charts


def test_bar_chart_arguments(data_page, visual_json):
    chart = data_page.add_bar_chart(**ARGS, series_var="Starting Size", show_legend=True, legend_position="Bottom",
                                    show_data_labels=True, y_axis_start=0, y_axis_end=9000, visual_title="Sales",
                                    x_axis_title="Store", y_axis_title="Sales")
    visual = visual_json(chart)["visual"]
    assert visual["visualType"] == "clusteredBarChart"
    assert "Series" in visual["query"]["queryState"]
    values = {name: {key: value["expr"]["Literal"]["Value"] for key, value in entries[0]["properties"].items()
                     if "expr" in value} for name, entries in visual["objects"].items()}
    assert values["legend"] == {"show": "true", "position": "'Bottom'"}
    assert values["labels"] == {"show": "true"}
    assert values["valueAxis"] == {"titleText": "'Sales'", "start": "0D", "end": "9000D"}
    assert values["categoryAxis"] == {"titleText": "'Store'"}
    assert visual_json(chart)["visual"]["visualContainerObjects"]["title"][0]["properties"]["text"]["expr"][
        "Literal"]["Value"] == "'Sales'"


def test_column_charts_take_the_shared_setters(data_page, visual_json):
    chart = (data_page.add_column_chart(**ARGS, series_var="Starting Size")
             .set_series_color("Large", "#4F6D89").set_x_axis(font_size=12))
    objects = visual_json(chart)["visual"]["objects"]
    assert objects["dataPoint"][0]["selector"]["data"][0]["scopeId"]["Comparison"]["Right"] == {
        "Literal": {"Value": "'Large'"}}
    with pytest.raises(ValueError, match="Markers"):
        chart.set_markers(show=True)


def test_bad_layout(data_page):
    with pytest.raises(ValueError, match="layout must be one of clustered, stacked, 100% stacked"):
        data_page.add_column_chart(**ARGS, layout="grouped")


def test_stacked_column_chart_matches_desktop(data_page, visual_json):
    # Step 05: changing the type to Stacked column chart changed only visualType (plus the random filter names).
    theirs = desktop_visual("03-add-clustered-column-chart", "05-change-to-stacked-column")["visual"]
    chart = data_page.add_column_chart(**ARGS, layout="stacked", y_axis_var_aggregation_type="Count")
    ours = visual_json(chart)["visual"]
    assert ours["visualType"] == theirs["visualType"] == "columnChart"
    assert ours["query"] == theirs["query"]


def test_space_between_categories_matches_desktop(data_page, visual_json):
    # Step 07: Space between categories 66% -> categoryAxis.innerPadding = 66L (a whole-number literal).
    theirs = desktop_visual("03-add-clustered-column-chart", "05-change-to-stacked-column",
                            "07-space-between-categories")["visual"]["objects"]["categoryAxis"][0]["properties"]
    chart = data_page.add_column_chart(**ARGS, layout="stacked").set_columns(space_between_categories=66)
    ours = visual_json(chart)["visual"]["objects"]["categoryAxis"][0]["properties"]
    assert {key: value for key, value in ours.items() if key != "titleText"} == theirs
    assert theirs["innerPadding"] == {"expr": {"Literal": {"Value": "66L"}}}


def test_set_columns_works_on_bar_charts_only_among_charts(data_page, visual_json):
    bar_chart = data_page.add_bar_chart(**ARGS).set_columns(space_between_categories=0)
    assert visual_json(bar_chart)["visual"]["objects"]["categoryAxis"][0]["properties"]["innerPadding"] == {
        "expr": {"Literal": {"Value": "0L"}}}
    with pytest.raises(ValueError, match="column and bar charts, not lineChart"):
        data_page.add_line_chart(**{**ARGS, "visual_id": "lc"}).set_columns(space_between_categories=10)


@pytest.mark.parametrize("bad", [101, -1, 20.5, True, "20"])
def test_set_columns_rejects_bad_values(data_page, bad):
    with pytest.raises(ValueError, match="space_between_categories"):
        data_page.add_column_chart(**ARGS).set_columns(space_between_categories=bad)


def test_decimal_places_match_desktop(data_page, visual_json):
    # Step 09: Y-axis > Values > Value decimal places 2 -> valueAxis.labelPrecision = 2L, a whole number.
    theirs = desktop_visual("03-add-clustered-column-chart", "05-change-to-stacked-column",
                            "07-space-between-categories", "09-y-axis-decimal-places")["visual"]["objects"]
    chart = data_page.add_column_chart(**ARGS, layout="stacked").set_y_axis(decimal_places=2)
    ours = visual_json(chart)["visual"]["objects"]["valueAxis"][0]["properties"]
    assert {key: value for key, value in ours.items() if key != "titleText"} == theirs["valueAxis"][0]["properties"]


def test_every_decimal_places_setting_is_a_whole_number(data_page, visual_json):
    chart = (data_page.add_line_chart(**{**ARGS, "visual_id": "lc"}, secondary_y_axis_var="Sales Last 180 Days")
             .set_data_labels(decimal_places=3).set_y_axis(decimal_places=3).set_x_axis(decimal_places=3)
             .set_secondary_y_axis(decimal_places=3))
    objects = visual_json(chart)["visual"]["objects"]
    for name, key in (("labels", "labelPrecision"), ("valueAxis", "labelPrecision"),
                      ("categoryAxis", "labelPrecision"), ("y2Axis", "secLabelPrecision")):
        assert objects[name][0]["properties"][key] == {"expr": {"Literal": {"Value": "3L"}}}, name


def test_hundred_percent_stacked_bar_chart_matches_desktop(data_page, visual_json):
    # Step 11: changing the type to 100% stacked bar chart changed only visualType, so bar charts keep the
    # column charts' wells and query.
    theirs = desktop_visual("03-add-clustered-column-chart", "05-change-to-stacked-column",
                            "07-space-between-categories", "09-y-axis-decimal-places",
                            "11-change-to-100-percent-stacked-bar")["visual"]
    chart = data_page.add_bar_chart(**ARGS, layout="100% stacked", y_axis_var_aggregation_type="Count")
    ours = visual_json(chart)["visual"]
    assert ours["visualType"] == theirs["visualType"] == "hundredPercentStackedBarChart"
    assert ours["query"] == theirs["query"]


STEPS_TO_13 = ("03-add-clustered-column-chart", "05-change-to-stacked-column", "07-space-between-categories",
               "09-y-axis-decimal-places", "11-change-to-100-percent-stacked-bar",
               "13-change-to-100-percent-stacked-column")


def test_hundred_percent_stacked_column_chart_matches_desktop(data_page, visual_json):
    # Step 13: the 100% stacked column chart; again only visualType changed.
    theirs = desktop_visual(*STEPS_TO_13)["visual"]
    chart = data_page.add_column_chart(**ARGS, layout="100% stacked", y_axis_var_aggregation_type="Count")
    ours = visual_json(chart)["visual"]
    assert ours["visualType"] == theirs["visualType"] == "hundredPercentStackedColumnChart"
    assert ours["query"] == theirs["query"]


STEPS_TO_15 = (*STEPS_TO_13, "15-change-to-clustered-bar")


def test_clustered_bar_chart_matches_desktop(data_page, visual_json):
    # Step 15: the clustered bar chart; only visualType changed.
    theirs = desktop_visual(*STEPS_TO_15)["visual"]
    chart = data_page.add_bar_chart(**ARGS, y_axis_var_aggregation_type="Count")
    ours = visual_json(chart)["visual"]
    assert ours["visualType"] == theirs["visualType"] == "clusteredBarChart"
    assert ours["query"] == theirs["query"]
