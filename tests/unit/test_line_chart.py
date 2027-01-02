"""Unit tests for Page.add_line_chart(), checked against a Power BI Desktop recording.

The recording is tools/pbipgen/recordings/line_chart: step 03 added a line chart
in Desktop (Name on the axis; the sales column landed in the Legend well),
step 05 moved the sales column to the Y well with Sum, step 07 put
Starting Size in the Legend well, step 09 moved the legend to Bottom Right,
step 11 turned markers on, step 13 turned data labels on, and step 15 set
their display units to Thousands and their minimum offset to 0, step 17
set the line width to 5, and step 19 removed the Legend field and added a
secondary y axis (Desktop refuses one while Legend has a field), step 21
set the y axis range to 0-5000, step 23 set the x axis text size to 14, and step 25 colored the secondary y
axis line with a theme color (Lines > Series > Color), and step 27 removed the
secondary y axis and put Starting Size in Legend (Desktop then dropped the
step 25 color, whose series was gone), step 29 colored the Large legend
line with the hex code #4F6D89, step 31 made the Large line dashed, and step 33 removed the legend field and
put Sales Last 180 Days back on the secondary y axis (Desktop chose Count for it),
and step 35 set the secondary y axis range to 0-5. Replaying the committed
patches of those steps rebuilds the visual.json Desktop saved.
"""

# pylint: disable=missing-function-docstring

import json
from pathlib import Path

import pytest

from powerbpy.chart import _Chart
from tools.pbipgen.diff import apply_patch

pytestmark = pytest.mark.unit

RECORDING = Path(__file__).resolve().parents[2] / "tools" / "pbipgen" / "recordings" / "line_chart"
ARGS = {"visual_id": "lc", "data_source": "sales_final_dataset", "x_axis_var": "Name",
        "y_axis_var": "Sales First 180 Days", "x_position": 10, "y_position": 0,
        "height": 280, "width": 280}


def desktop_visual(*steps):
    """The line chart's visual.json as Desktop saved it after the given steps."""
    visual = None
    for step in steps:
        patches = json.loads((RECORDING / step / "changes.patch.json").read_text(encoding="utf-8"))
        operations = [ops for file, ops in patches.items() if file.endswith("visual.json")]
        assert len(operations) == 1
        visual = apply_patch(visual, operations[0])
    return visual


def test_line_chart_query_matches_desktop(data_page, visual_json):
    ours = visual_json(data_page.add_line_chart(**ARGS))["visual"]
    theirs = desktop_visual("03-add-line-chart", "05-y-axis-sum")["visual"]
    assert ours["visualType"] == theirs["visualType"] == "lineChart"
    ours_query = ours["query"]
    theirs_query = theirs["query"]
    # Desktop kept the queryRef from when the column was first added without
    # Sum ("CountNonNull(...)"); the Function code (0 = Sum) and the display
    # name show it is summed, which is what powerbpy writes.
    theirs_y = theirs_query["queryState"]["Y"]["projections"][0]
    assert theirs_y["queryRef"] == "CountNonNull(sales_final_dataset.Sales First 180 Days)"
    theirs_y["queryRef"] = "Sum(sales_final_dataset.Sales First 180 Days)"
    assert ours_query == theirs_query


def test_series_var_matches_desktops_legend_well(data_page, visual_json):
    # Step 07 dragged Starting Size into the Legend well of the finished chart.
    ours = visual_json(data_page.add_line_chart(**ARGS, series_var="Starting Size"))["visual"]["query"]
    theirs = desktop_visual("03-add-line-chart", "05-y-axis-sum", "07-legend-field")["visual"]["query"]
    theirs["queryState"]["Y"]["projections"][0]["queryRef"] = "Sum(sales_final_dataset.Sales First 180 Days)"
    assert ours == theirs


def test_line_chart_defaults(data_page, visual_json):
    chart = data_page.add_line_chart(**ARGS)
    data = visual_json(chart)
    assert chart in data_page.visuals
    objects = data["visual"]["objects"]
    assert objects["categoryAxis"][0]["properties"]["titleText"]["expr"]["Literal"]["Value"] == "'Name'"
    assert objects["valueAxis"][0]["properties"]["titleText"]["expr"]["Literal"]["Value"] == "'Sales First 180 Days'"
    y_axis = data["visual"]["query"]["queryState"]["Y"]["projections"][0]
    assert y_axis["field"]["Aggregation"]["Function"] == 0
    assert "Series" not in data["visual"]["query"]["queryState"]
    alt_text = data["visual"]["visualContainerObjects"]["general"][0]["properties"]["altText"]
    assert alt_text["expr"]["Literal"]["Value"] == "'A line chart'"


def test_line_chart_options(data_page, visual_json):
    data = visual_json(data_page.add_line_chart(
        **ARGS, y_axis_var_aggregation_type="Avg", x_axis_title="Store", y_axis_title="Sales",
        visual_title="Sales by store"))
    objects = data["visual"]["objects"]
    assert objects["categoryAxis"][0]["properties"]["titleText"]["expr"]["Literal"]["Value"] == "'Store'"
    assert objects["valueAxis"][0]["properties"]["titleText"]["expr"]["Literal"]["Value"] == "'Sales'"
    assert data["visual"]["query"]["queryState"]["Y"]["projections"][0]["field"]["Aggregation"]["Function"] == 1
    with pytest.raises(ValueError):
        data_page.add_line_chart(**{**ARGS, "visual_id": "bad"}, y_axis_var_aggregation_type="Mode")


def test_legend_position_matches_desktop(data_page, visual_json):
    # Step 09 changed Format visual > Legend > Position from Top Left to Bottom Right.
    ours = visual_json(data_page.add_line_chart(**ARGS, series_var="Starting Size",
                                                legend_position="BottomRight"))["visual"]
    theirs = desktop_visual("03-add-line-chart", "05-y-axis-sum", "07-legend-field",
                            "09-legend-position-bottom-right")["visual"]
    assert ours["objects"]["legend"] == theirs["objects"]["legend"]


def test_no_legend_object_unless_asked(data_page, visual_json):
    assert "legend" not in visual_json(data_page.add_line_chart(**ARGS))["visual"]["objects"]


def test_set_legend_merges_and_encodes(data_page, visual_json):
    chart = data_page.add_line_chart(**ARGS, series_var="Starting Size", legend_position="Top")
    assert chart.set_legend(show=True, font_size=12, font_color="#252423", title_text="Size",
                            bold=True) is chart
    chart.set_legend(position="RightCenter")
    properties = visual_json(chart)["visual"]["objects"]["legend"][0]["properties"]
    values = {key: value["expr"]["Literal"]["Value"] for key, value in properties.items() if "expr" in value}
    assert values == {"position": "'RightCenter'", "show": "true", "fontSize": "12D",
                      "titleText": "'Size'", "bold": "true"}
    assert properties["labelColor"]["solid"]["color"]["expr"]["Literal"]["Value"] == "'#252423'"
    assert len(visual_json(chart)["visual"]["objects"]["legend"]) == 1


@pytest.mark.parametrize("bad", [{"position": "Middle"}, {"font_size": 7}, {"font_size": True},
                                 {"font_color": "red"}, {"show": "yes"}, {"italic": 1}])
def test_set_legend_rejects_bad_values(data_page, bad):
    chart = data_page.add_line_chart(**ARGS)
    with pytest.raises(ValueError):
        chart.set_legend(**bad)


def test_update_object_keeps_selected_entries(data_page):
    chart = data_page.add_line_chart(**ARGS)
    chart.set_object("dataPoint", {"showAllDataPoints": True}, selector={"metadata": "x"})
    chart.update_object("dataPoint", {"fill": "#000000"})
    entries = chart.visual_json["visual"]["objects"]["dataPoint"]
    assert [("selector" in entry, sorted(entry["properties"])) for entry in entries] == [
        (False, ["fill"]), (True, ["showAllDataPoints"])]


def test_markers_match_desktop(data_page, visual_json):
    # Step 11 turned Format visual > Markers on; Desktop wrote lineStyles.showMarker.
    ours = visual_json(data_page.add_line_chart(**ARGS, series_var="Starting Size",
                                                legend_position="BottomRight", show_markers=True))["visual"]
    theirs = desktop_visual("03-add-line-chart", "05-y-axis-sum", "07-legend-field",
                            "09-legend-position-bottom-right", "11-markers-on")["visual"]
    assert ours["objects"]["lineStyles"] == theirs["objects"]["lineStyles"]
    assert ours["objects"]["legend"] == theirs["objects"]["legend"]


def test_set_markers_options(data_page, visual_json):
    chart = data_page.add_line_chart(**ARGS).set_markers(show=True, shape="diamond", size=6, color="#118DFF")
    properties = visual_json(chart)["visual"]["objects"]["lineStyles"][0]["properties"]
    assert {key: value["expr"]["Literal"]["Value"] for key, value in properties.items() if "expr" in value} == {
        "showMarker": "true", "markerShape": "'diamond'", "markerSize": "6D"}
    assert properties["markerColor"]["solid"]["color"]["expr"]["Literal"]["Value"] == "'#118DFF'"
    assert "lineStyles" not in visual_json(data_page.add_line_chart(**{**ARGS, "visual_id": "plain"}))["visual"]["objects"]


@pytest.mark.parametrize("bad", [{"show": "on"}, {"shape": "star"}, {"size": 0}, {"size": True}, {"color": "blue"}])
def test_set_markers_rejects_bad_values(data_page, bad):
    with pytest.raises(ValueError):
        data_page.add_line_chart(**ARGS).set_markers(**bad)


def test_markers_need_a_line_or_area_chart(data_page):
    column_chart = data_page.add_chart(visual_id="col", chart_type="columnChart", data_source="sales_final_dataset",
                                       x_axis_title="Name", y_axis_title="Sales", x_axis_var="Name",
                                       y_axis_var="Sales First 180 Days", y_axis_var_aggregation_type="Sum",
                                       x_position=0, y_position=0, height=200, width=200)
    with pytest.raises(ValueError, match="lineChart"):
        column_chart.set_markers(show=True)


ALL_STEPS = ("03-add-line-chart", "05-y-axis-sum", "07-legend-field", "09-legend-position-bottom-right",
             "11-markers-on", "13-data-labels-on")


def test_whole_recorded_chart_matches_desktop(data_page, visual_json):
    # Everything recorded so far, built in one call, against the visual Desktop saved after step 13.
    ours = visual_json(data_page.add_line_chart(
        **ARGS, series_var="Starting Size", legend_position="BottomRight",
        show_markers=True, show_data_labels=True))["visual"]
    theirs = desktop_visual(*ALL_STEPS)["visual"]
    theirs["query"]["queryState"]["Y"]["projections"][0]["queryRef"] = "Sum(sales_final_dataset.Sales First 180 Days)"
    assert ours["query"] == theirs["query"]
    assert ours["visualType"] == theirs["visualType"]
    # Desktop has no axis titles (none were typed); everything else in objects matches.
    assert {key: value for key, value in ours["objects"].items()
            if key not in ("categoryAxis", "valueAxis")} == theirs["objects"]


def test_set_data_labels_options(data_page, visual_json):
    chart = data_page.add_line_chart(**ARGS).set_data_labels(show=True, position="Above", font_size=10,
                                                             color="#252423", italic=True)
    properties = visual_json(chart)["visual"]["objects"]["labels"][0]["properties"]
    assert {key: value["expr"]["Literal"]["Value"] for key, value in properties.items() if "expr" in value} == {
        "show": "true", "labelPosition": "'Above'", "fontSize": "10D", "italic": "true"}
    assert properties["color"]["solid"]["color"]["expr"]["Literal"]["Value"] == "'#252423'"


@pytest.mark.parametrize("bad", [{"show": 1}, {"position": "Left"}, {"font_size": 61}, {"color": "#12"}])
def test_set_data_labels_rejects_bad_values(data_page, bad):
    with pytest.raises(ValueError):
        data_page.add_line_chart(**ARGS).set_data_labels(**bad)


def test_display_units_and_offset_match_desktop(data_page, visual_json):
    # Step 15: Display units = Thousands, Minimum offset = 0 (Desktop adds optimizeLabelDisplay = false).
    chart = data_page.add_line_chart(**ARGS, show_data_labels=True)
    chart.set_data_labels(display_units="Thousands", minimum_offset=0)
    theirs = desktop_visual(*ALL_STEPS, "15-data-labels-thousands")["visual"]["objects"]["labels"]
    assert visual_json(chart)["visual"]["objects"]["labels"] == theirs


def test_decimal_places_are_written_like_other_numbers(data_page, visual_json):
    chart = data_page.add_line_chart(**ARGS).set_data_labels(decimal_places=1, display_units="None")
    properties = visual_json(chart)["visual"]["objects"]["labels"][0]["properties"]
    assert properties["labelPrecision"]["expr"]["Literal"]["Value"] == "1L"  # whole number (column step 09)
    assert properties["labelDisplayUnits"]["expr"]["Literal"]["Value"] == "1D"


@pytest.mark.parametrize("bad", [{"display_units": "thousands"}, {"display_units": 1000}, {"decimal_places": 1.5},
                                 {"decimal_places": -1}, {"minimum_offset": -2}, {"minimum_offset": False}])
def test_set_data_labels_rejects_bad_numbers(data_page, bad):
    with pytest.raises(ValueError):
        data_page.add_line_chart(**ARGS).set_data_labels(**bad)


def test_line_width_matches_desktop(data_page, visual_json):
    # Step 17: Lines > Width = 5, merged into the lineStyles entry that holds showMarker.
    chart = data_page.add_line_chart(**ARGS, show_markers=True, line_width=5)
    theirs = desktop_visual(*ALL_STEPS, "15-data-labels-thousands", "17-line-width-5")["visual"]["objects"]
    assert visual_json(chart)["visual"]["objects"]["lineStyles"] == theirs["lineStyles"]


def test_set_lines_options(data_page, visual_json):
    chart = data_page.add_line_chart(**ARGS).set_lines(width=2.5, style="dashed", interpolation="smooth",
                                                      color="#118DFF", shade_area=True)
    properties = visual_json(chart)["visual"]["objects"]["lineStyles"][0]["properties"]
    assert {key: value["expr"]["Literal"]["Value"] for key, value in properties.items() if "expr" in value} == {
        "strokeWidth": "2.5D", "lineStyle": "'dashed'", "lineChartType": "'smooth'", "areaShow": "true"}
    assert properties["strokeColor"]["solid"]["color"]["expr"]["Literal"]["Value"] == "'#118DFF'"


@pytest.mark.parametrize("bad", [{"width": 0}, {"width": "5"}, {"style": "custom"}, {"interpolation": "curved"},
                                 {"color": "#GGGGGG"}, {"shade_area": "yes"}])
def test_set_lines_rejects_bad_values(data_page, bad):
    with pytest.raises(ValueError):
        data_page.add_line_chart(**ARGS).set_lines(**bad)


def test_lines_need_a_line_or_area_chart(data_page):
    bar_chart = data_page.add_chart(visual_id="bar", chart_type="barChart", data_source="sales_final_dataset",
                              x_axis_title="Name", y_axis_title="Sales", x_axis_var="Name",
                              y_axis_var="Sales First 180 Days", y_axis_var_aggregation_type="Sum",
                              x_position=0, y_position=0, height=200, width=200)
    with pytest.raises(ValueError, match="Lines can only be set"):
        bar_chart.set_lines(width=3)


STEPS_TO_19 = (*ALL_STEPS, "15-data-labels-thousands", "17-line-width-5", "19-secondary-y")


def test_secondary_y_axis_matches_desktop(data_page, visual_json):
    chart = data_page.add_line_chart(**ARGS, secondary_y_axis_var="Sales Last 180 Days",
                                     legend_position="BottomRight", show_markers=True, line_width=5,
                                     show_data_labels=True)
    chart.set_data_labels(display_units="Thousands", minimum_offset=0)
    ours = visual_json(chart)["visual"]
    theirs = desktop_visual(*STEPS_TO_19)["visual"]
    # Desktop's CountNonNull queryRef quirk (see test_line_chart_query_matches_desktop), on both value wells
    for role, column in (("Y", "Sales First 180 Days"), ("Y2", "Sales Last 180 Days")):
        projection = theirs["query"]["queryState"][role]["projections"][0]
        assert projection["queryRef"] == f"CountNonNull(sales_final_dataset.{column})"
        projection["queryRef"] = f"Sum(sales_final_dataset.{column})"
    assert ours["query"] == theirs["query"]
    assert {key: value for key, value in ours["objects"].items()
            if key not in ("categoryAxis", "valueAxis")} == theirs["objects"]


def test_secondary_y_axis_rules(data_page, visual_json):
    with pytest.raises(ValueError, match="legend"):
        data_page.add_line_chart(**ARGS, series_var="Starting Size", secondary_y_axis_var="Sales Last 180 Days")
    with pytest.raises(ValueError, match="secondary_y_axis_var_aggregation_type"):
        data_page.add_line_chart(**ARGS, secondary_y_axis_var="Sales Last 180 Days",
                                 secondary_y_axis_var_aggregation_type="Mode")
    with pytest.raises(ValueError, match="lineChart"):
        _Chart(data_page, visual_id="col", chart_type="columnChart", data_source="sales_final_dataset",
               visual_title=None, x_axis_title="Name", y_axis_title="Sales", x_axis_var="Name",
               y_axis_var="Sales First 180 Days", y_axis_var_aggregation_type="Sum", x_position=0, y_position=0,
               height=200, width=200, tab_order=-1001, z_position=6000, parent_group_id=None,
               background_color=None, background_color_alpha=None, secondary_y_axis_var="Sales Last 180 Days")
    chart = data_page.add_line_chart(**ARGS, secondary_y_axis_var="Sales Last 180 Days",
                                     secondary_y_axis_var_aggregation_type="Avg")
    y2 = visual_json(chart)["visual"]["query"]["queryState"]["Y2"]["projections"][0]
    assert (y2["field"]["Aggregation"]["Function"], y2["queryRef"], y2["nativeQueryRef"]) == (
        1, "Avg(sales_final_dataset.Sales Last 180 Days)", "Avg of Sales Last 180 Days")
    assert chart in data_page.visuals


def test_y_axis_range_matches_desktop(data_page, visual_json):
    # Step 21: Y-axis > Range, Minimum 0 and Maximum 5000 -> valueAxis.start / end.
    chart = data_page.add_line_chart(**ARGS, y_axis_start=0, y_axis_end=5000)
    theirs = desktop_visual(*STEPS_TO_19, "21-y-axis-range")["visual"]["objects"]["valueAxis"]
    ours = visual_json(chart)["visual"]["objects"]["valueAxis"]
    # powerbpy also writes the axis title (titleText); everything Desktop wrote matches.
    assert {key: value for key, value in ours[0]["properties"].items() if key != "titleText"} == theirs[0]["properties"]
    assert ours[0]["properties"]["titleText"]["expr"]["Literal"]["Value"] == "'Sales First 180 Days'"


def test_set_y_axis_options(data_page, visual_json):
    chart = data_page.add_line_chart(**ARGS).set_y_axis(
        start=-10.5, show=True, show_title=False, display_units="Millions", decimal_places=2, log_scale=False,
        invert=True, show_gridlines=False, font_size=9, color="#605E5C")
    properties = visual_json(chart)["visual"]["objects"]["valueAxis"][0]["properties"]
    assert {key: value["expr"]["Literal"]["Value"] for key, value in properties.items() if "expr" in value} == {
        "titleText": "'Sales First 180 Days'", "start": "-10.5D", "show": "true", "showAxisTitle": "false",
        "labelDisplayUnits": "1000000D", "labelPrecision": "2L", "logAxisScale": "false", "invertAxis": "true",
        "gridlineShow": "false", "fontSize": "9D"}
    assert properties["labelColor"]["solid"]["color"]["expr"]["Literal"]["Value"] == "'#605E5C'"


@pytest.mark.parametrize("bad", [{"start": "0"}, {"end": True}, {"start": 10, "end": 5}, {"display_units": "K"},
                                 {"decimal_places": -1}, {"invert": 1}, {"font_size": 100}, {"color": "grey"}])
def test_set_y_axis_rejects_bad_values(data_page, bad):
    with pytest.raises(ValueError):
        data_page.add_line_chart(**ARGS).set_y_axis(**bad)


def test_x_axis_font_size_matches_desktop(data_page, visual_json):
    # Step 23: X-axis > Values > Text size 14 -> categoryAxis.fontSize = 14D.
    chart = data_page.add_line_chart(**ARGS).set_x_axis(font_size=14)
    theirs = desktop_visual(*STEPS_TO_19, "21-y-axis-range", "23-x-axis-font-size-14")["visual"]["objects"]
    ours = visual_json(chart)["visual"]["objects"]["categoryAxis"][0]["properties"]
    assert {key: value for key, value in ours.items() if key != "titleText"} == theirs["categoryAxis"][0]["properties"]
    assert ours["titleText"]["expr"]["Literal"]["Value"] == "'Name'"


def test_font_sizes_use_the_recorded_format(data_page, visual_json):
    # Every setter writes font sizes the way Desktop wrote the x axis one (14D, step 23).
    chart = (data_page.add_line_chart(**ARGS).set_legend(font_size=14).set_data_labels(font_size=14)
             .set_y_axis(font_size=14).set_x_axis(font_size=14))
    objects = visual_json(chart)["visual"]["objects"]
    for name in ("legend", "labels", "valueAxis", "categoryAxis"):
        assert objects[name][0]["properties"]["fontSize"] == {"expr": {"Literal": {"Value": "14D"}}}, name


def test_set_x_axis_options(data_page, visual_json):
    chart = data_page.add_line_chart(**ARGS).set_x_axis(
        axis_type="Categorical", show=True, show_title=False, title_text="Store", concatenate_labels=False,
        show_gridlines=True, color="#605E5C")
    properties = visual_json(chart)["visual"]["objects"]["categoryAxis"][0]["properties"]
    assert {key: value["expr"]["Literal"]["Value"] for key, value in properties.items() if "expr" in value} == {
        "titleText": "'Store'", "axisType": "'Categorical'", "show": "true", "showAxisTitle": "false",
        "concatenateLabels": "false", "gridlineShow": "true"}
    continuous = data_page.add_line_chart(**{**ARGS, "visual_id": "c2"}).set_x_axis(
        axis_type="Continuous", start=1, end=9, invert=False, display_units="None", decimal_places=1)
    properties = visual_json(continuous)["visual"]["objects"]["categoryAxis"][0]["properties"]
    assert {key: properties[key]["expr"]["Literal"]["Value"] for key in
            ("axisType", "start", "end", "invertAxis", "labelDisplayUnits", "labelPrecision")} == {
        "axisType": "'Scalar'", "start": "1D", "end": "9D", "invertAxis": "false", "labelDisplayUnits": "1D",
        "labelPrecision": "1L"}


@pytest.mark.parametrize("bad", [{"axis_type": "Scalar"}, {"start": "a"}, {"start": 3, "end": 3},
                                 {"concatenate_labels": "yes"}, {"font_size": 7}, {"color": "red"},
                                 {"display_units": "k"}, {"decimal_places": 1.5}])
def test_set_x_axis_rejects_bad_values(data_page, bad):
    with pytest.raises(ValueError):
        data_page.add_line_chart(**ARGS).set_x_axis(**bad)


STEPS_TO_25 = (*STEPS_TO_19, "21-y-axis-range", "23-x-axis-font-size-14", "25-line-color-one-series")


def test_series_color_matches_desktop(data_page, visual_json):
    # Step 25: one line's color is dataPoint.fill, selected by the series' queryRef.
    # Desktop wrote the preset as a theme color; powerbpy only takes hex codes, so the fill differs
    # by design and the rest of the entry must match.
    chart = data_page.add_line_chart(**ARGS, secondary_y_axis_var="Sales Last 180 Days")
    chart.set_series_color("Sales Last 180 Days", "#D64550")
    theirs = desktop_visual(*STEPS_TO_25)["visual"]["objects"]["dataPoint"]
    ours = visual_json(chart)["visual"]["objects"]["dataPoint"]
    # Desktop's selector uses its CountNonNull queryRef (the quirk in test_line_chart_query_matches_desktop);
    # ours uses our own queryRef, so it names the same projection.
    assert theirs[0]["selector"] == {"metadata": "CountNonNull(sales_final_dataset.Sales Last 180 Days)"}
    assert ours[0]["selector"] == {"metadata": "Sum(sales_final_dataset.Sales Last 180 Days)"}
    assert list(ours[0]["properties"]) == list(theirs[0]["properties"]) == ["fill"]
    assert list(ours[0]["properties"]["fill"]["solid"]["color"]) == list(theirs[0]["properties"]["fill"]["solid"]["color"])
    assert ours[0]["properties"]["fill"] == {"solid": {"color": {"expr": {"Literal": {"Value": "'#D64550'"}}}}}
    query = visual_json(chart)["visual"]["query"]["queryState"]
    assert ours[0]["selector"]["metadata"] == query["Y2"]["projections"][0]["queryRef"]


def test_series_color_per_series_and_merging(data_page, visual_json):
    chart = (data_page.add_line_chart(**ARGS, secondary_y_axis_var="Sales Last 180 Days")
             .set_series_color("Sales First 180 Days", "#D64550")
             .set_series_color("Sales Last 180 Days", "#E3EF3A")
             .set_series_color("Sales First 180 Days", "#118DFF")
             .set_lines(width=3))
    objects = visual_json(chart)["visual"]["objects"]
    assert [(entry["selector"]["metadata"], entry["properties"]["fill"]) for entry in objects["dataPoint"]] == [
        ("Sum(sales_final_dataset.Sales First 180 Days)",
         {"solid": {"color": {"expr": {"Literal": {"Value": "'#118DFF'"}}}}}),
        ("Sum(sales_final_dataset.Sales Last 180 Days)",
         {"solid": {"color": {"expr": {"Literal": {"Value": "'#E3EF3A'"}}}}}),
    ]
    assert "selector" not in objects["lineStyles"][0]


@pytest.mark.parametrize(("args", "kwargs", "message"), [
    (("Sales First 180 Days", None), {}, "hex code"),
    (("Name", "#D64550"), {}, "value columns"),
    (("Sales First 180 Days", "red"), {}, "color"),
    (("Sales First 180 Days", 5), {}, "color"),
])
def test_set_series_color_rejects_bad_values(data_page, args, kwargs, message):
    with pytest.raises(ValueError, match=message):
        data_page.add_line_chart(**ARGS).set_series_color(*args, **kwargs)


def test_set_series_color_takes_only_hex_codes(data_page):
    # Theme colors are deliberately not accepted (the user's decision, 2027-01-02).
    chart = data_page.add_line_chart(**ARGS)
    with pytest.raises(TypeError):
        chart.set_series_color("Sales First 180 Days", theme_color=5)  # pylint: disable=unexpected-keyword-arg
    with pytest.raises(TypeError):
        chart.set_series_color("Sales First 180 Days")  # pylint: disable=no-value-for-parameter


STEPS_TO_27 = (*STEPS_TO_25, "27-legend-instead-of-secondary-y")


def test_legend_after_secondary_y_matches_desktop(data_page, visual_json):
    theirs = desktop_visual(*STEPS_TO_27)["visual"]
    assert "Y2" not in theirs["query"]["queryState"] and "dataPoint" not in theirs["objects"]
    chart = data_page.add_line_chart(**ARGS, series_var="Starting Size")
    ours = visual_json(chart)["visual"]["query"]
    projection = theirs["query"]["queryState"]["Y"]["projections"][0]
    projection["queryRef"] = projection["queryRef"].replace("CountNonNull(", "Sum(")  # Desktop's quirk
    assert ours == theirs["query"]


def test_legend_series_color_matches_desktop(data_page, visual_json):
    # Step 29: on a legend chart, a line is picked by a data selector (legend field = value).
    chart = data_page.add_line_chart(**ARGS, series_var="Starting Size").set_series_color("Large", "#4F6D89")
    theirs = desktop_visual(*STEPS_TO_27, "29-legend-series-color-large")["visual"]["objects"]["dataPoint"]
    assert visual_json(chart)["visual"]["objects"]["dataPoint"] == theirs


def test_legend_series_colors_per_value(data_page, visual_json):
    chart = (data_page.add_line_chart(**ARGS, series_var="Starting Size")
             .set_series_color("Large", "#4F6D89").set_series_color("Small", "#D64550")
             .set_series_color("Large", "#118DFF"))
    entries = visual_json(chart)["visual"]["objects"]["dataPoint"]
    values = [entry["selector"]["data"][0]["scopeId"]["Comparison"]["Right"]["Literal"]["Value"] for entry in entries]
    colors = [entry["properties"]["fill"]["solid"]["color"]["expr"]["Literal"]["Value"] for entry in entries]
    assert list(zip(values, colors)) == [("'Large'", "'#118DFF'"), ("'Small'", "'#D64550'")]


def test_legend_series_color_needs_a_text_value(data_page):
    chart = data_page.add_line_chart(**ARGS, series_var="Starting Size")
    with pytest.raises(ValueError, match="value of the legend field"):
        chart.set_series_color(3, "#4F6D89")


def test_one_line_style_matches_desktop(data_page, visual_json):
    # Step 31: Lines > Series: Large > Line style: Dashed -> a lineStyles entry with the legend value's
    # selector, after the whole-chart entry (markers on, width 5 from steps 11 and 17).
    chart = (data_page.add_line_chart(**ARGS, series_var="Starting Size", show_markers=True, line_width=5)
             .set_lines(style="dashed", series="Large"))
    theirs = desktop_visual(*STEPS_TO_27, "29-legend-series-color-large",
                            "31-legend-series-large-dashed")["visual"]["objects"]["lineStyles"]
    assert visual_json(chart)["visual"]["objects"]["lineStyles"] == theirs


def test_one_line_settings_merge_per_series(data_page, visual_json):
    chart = (data_page.add_line_chart(**ARGS, secondary_y_axis_var="Sales Last 180 Days")
             .set_lines(style="dotted", series="Sales Last 180 Days")
             .set_lines(width=2)
             .set_markers(show=True, shape="diamond", series="Sales Last 180 Days")
             .set_lines(width=6, series="Sales First 180 Days"))
    entries = visual_json(chart)["visual"]["objects"]["lineStyles"]
    summary = [(entry.get("selector", {}).get("metadata"),
                {key: value["expr"]["Literal"]["Value"] for key, value in entry["properties"].items()})
               for entry in entries]
    assert summary == [
        (None, {"strokeWidth": "2D"}),
        ("Sum(sales_final_dataset.Sales Last 180 Days)",
         {"lineStyle": "'dotted'", "showMarker": "true", "markerShape": "'diamond'"}),
        ("Sum(sales_final_dataset.Sales First 180 Days)", {"strokeWidth": "6D"}),
    ]


def test_one_line_settings_reject_bad_series(data_page):
    chart = data_page.add_line_chart(**ARGS, series_var="Starting Size")
    with pytest.raises(ValueError, match="value of the legend field"):
        chart.set_lines(style="dashed", series=1)
    with pytest.raises(ValueError, match="value columns"):
        data_page.add_line_chart(**{**ARGS, "visual_id": "x"}).set_markers(show=True, series="Name")
    with pytest.raises(ValueError, match="set_series_color"):
        chart.set_lines(color="#D64550", series="Large")


STEPS_TO_33 = (*STEPS_TO_27, "29-legend-series-color-large", "31-legend-series-large-dashed",
               "33-secondary-y-instead-of-legend")


def test_secondary_y_count_matches_desktop(data_page, visual_json):
    # Step 33: Desktop summarised the secondary y column with Count this time (Function 5).
    theirs = desktop_visual(*STEPS_TO_33)["visual"]
    y2 = theirs["query"]["queryState"]["Y2"]["projections"][0]
    assert (y2["field"]["Aggregation"]["Function"], y2["nativeQueryRef"]) == (5, "Count of Sales Last 180 Days")
    # Desktop kept step 29's and 31's entries for the Large legend line, though the legend is gone.
    assert [entry["selector"]["data"][0]["scopeId"]["Comparison"]["Right"] for entry in theirs["objects"]["dataPoint"]] \
        == [{"Literal": {"Value": "'Large'"}}]
    # Desktop's Count is CountNonNull (Function 5), and so is powerbpy's "Count".
    chart = data_page.add_line_chart(**ARGS, secondary_y_axis_var="Sales Last 180 Days",
                                     secondary_y_axis_var_aggregation_type="Count")
    y = theirs["query"]["queryState"]["Y"]["projections"][0]
    y["queryRef"] = y["queryRef"].replace("CountNonNull(", "Sum(")  # left over from Desktop's first default
    assert visual_json(chart)["visual"]["query"] == theirs["query"]


def test_secondary_y_axis_range_matches_desktop(data_page, visual_json):
    # Step 35: Secondary y-axis > Range 0-5 -> a y2Axis object with secStart / secEnd.
    theirs = desktop_visual(*STEPS_TO_33, "35-secondary-y-axis-range")["visual"]["objects"]["y2Axis"]
    chart = data_page.add_line_chart(**ARGS, secondary_y_axis_var="Sales Last 180 Days",
                                     secondary_y_axis_start=0, secondary_y_axis_end=5)
    assert visual_json(chart)["visual"]["objects"]["y2Axis"] == theirs
    same = data_page.add_line_chart(**{**ARGS, "visual_id": "lc2"}, secondary_y_axis_var="Sales Last 180 Days")
    same.set_secondary_y_axis(start=0, end=5)
    assert visual_json(same)["visual"]["objects"]["y2Axis"] == theirs


def test_set_secondary_y_axis_options(data_page, visual_json):
    chart = data_page.add_line_chart(**ARGS, secondary_y_axis_var="Sales Last 180 Days").set_secondary_y_axis(
        show=True, show_title=False, title_text="Later sales", display_units="Thousands", decimal_places=1,
        log_scale=False, font_size=12, color="#605E5C")
    properties = visual_json(chart)["visual"]["objects"]["y2Axis"][0]["properties"]
    assert {key: value["expr"]["Literal"]["Value"] for key, value in properties.items() if "expr" in value} == {
        "show": "true", "secShowAxisTitle": "false", "secTitleText": "'Later sales'",
        "secLabelDisplayUnits": "1000D", "secLabelPrecision": "1L", "secLogAxisScale": "false", "secFontSize": "12D"}
    assert properties["secLabelColor"]["solid"]["color"]["expr"]["Literal"]["Value"] == "'#605E5C'"
    assert "start" not in visual_json(chart)["visual"]["objects"]["valueAxis"][0]["properties"]


def test_secondary_y_axis_needs_a_secondary_value(data_page):
    with pytest.raises(ValueError, match="no secondary y axis"):
        data_page.add_line_chart(**ARGS).set_secondary_y_axis(start=0)
    with pytest.raises(ValueError, match="no secondary y axis"):
        data_page.add_line_chart(**{**ARGS, "visual_id": "x"}, secondary_y_axis_end=5)


@pytest.mark.parametrize("bad", [{"start": "0"}, {"start": 5, "end": 1}, {"log_scale": "no"}, {"font_size": 61},
                                 {"color": "blue"}, {"display_units": "K"}])
def test_set_secondary_y_axis_rejects_bad_values(data_page, bad):
    chart = data_page.add_line_chart(**ARGS, secondary_y_axis_var="Sales Last 180 Days")
    with pytest.raises(ValueError):
        chart.set_secondary_y_axis(**bad)
