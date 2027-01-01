"""Unit tests for Page.add_line_chart(), checked against a Power BI Desktop recording.

The recording is tools/pbipgen/recordings/line_chart: step 03 added a line chart
in Desktop (Name on the axis; the sales column landed in the Legend well),
step 05 moved the sales column to the Y well with Sum, and step 07 put
Starting Size in the Legend well. Replaying the committed
patches of those steps rebuilds the visual.json Desktop saved.
"""

# pylint: disable=missing-function-docstring

import json
from pathlib import Path

import pytest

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
