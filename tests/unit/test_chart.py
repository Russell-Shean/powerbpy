"""Unit tests for charts (_Chart via Page.add_chart)."""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison

import pytest

BASE = {"visual_id": "chart", "data_source": "colony", "visual_title": "Lost colonies",
        "x_axis_title": "Year", "y_axis_title": "Colonies", "x_axis_var": "year",
        "y_axis_var": "colony_lost", "y_axis_var_aggregation_type": "Sum",
        "x_position": 0, "y_position": 0, "height": 300, "width": 400}

# Power BI's QueryAggregateFunction enum
AGGREGATION_CODES = {"Sum": 0, "Avg": 1, "Count": 5, "Min": 3, "Max": 4}  # Count is Desktop's (CountNonNull)


@pytest.mark.parametrize("chart_type", ["columnChart", "barChart", "lineChart", "pieChart"])
def test_chart_type(data_page, visual_json, chart_type):
    data = visual_json(data_page.add_chart(**{**BASE, "chart_type": chart_type}))
    assert data["visual"]["visualType"] == chart_type


def test_default_chart_type_is_column(data_page, visual_json):
    assert visual_json(data_page.add_chart(**BASE))["visual"]["visualType"] == "columnChart"


def test_category_projection(data_page, visual_json):
    query = visual_json(data_page.add_chart(**BASE))["visual"]["query"]["queryState"]
    category = query["Category"]["projections"][0]
    assert category["field"]["Column"] == {"Expression": {"SourceRef": {"Entity": "colony"}},
                                           "Property": "year"}
    assert category["queryRef"] == "colony.year"
    assert category["nativeQueryRef"] == "year"


def test_value_projection(data_page, visual_json):
    y_axis = visual_json(data_page.add_chart(**BASE))["visual"]["query"]["queryState"]["Y"]
    projection = y_axis["projections"][0]
    column = projection["field"]["Aggregation"]["Expression"]["Column"]
    assert column["Property"] == "colony_lost"
    assert projection["queryRef"] == "Sum(colony.colony_lost)"
    assert projection["nativeQueryRef"] == "Sum of colony_lost"


def test_sort_and_axis_titles(data_page, visual_json):
    visual = visual_json(data_page.add_chart(**BASE))["visual"]
    assert visual["query"]["sortDefinition"]["sort"][0]["direction"] == "Descending"
    assert visual["objects"]["categoryAxis"][0]["properties"]["titleText"]["expr"]["Literal"]["Value"] == "'Year'"
    assert visual["objects"]["valueAxis"][0]["properties"]["titleText"]["expr"]["Literal"]["Value"] == "'Colonies'"


def test_visual_title(data_page, visual_json):
    title = visual_json(data_page.add_chart(**BASE))["visual"]["visualContainerObjects"]["title"]
    assert title[0]["properties"]["text"]["expr"]["Literal"]["Value"] == "'Lost colonies'"


def test_default_background_is_white(data_page, visual_json):
    background = visual_json(data_page.add_chart(**BASE))["visual"]["visualContainerObjects"]["background"]
    assert background[2]["properties"]["color"]["solid"]["color"]["expr"]["Literal"]["Value"] == "'#FFFFFF'"


def test_sum_aggregation_code(data_page, visual_json):
    y_axis = visual_json(data_page.add_chart(**BASE))["visual"]["query"]["queryState"]["Y"]
    assert y_axis["projections"][0]["field"]["Aggregation"]["Function"] == 0


@pytest.mark.parametrize("aggregation", ["Avg", "Count", "Min", "Max"])
def test_aggregation_code_matches_type(data_page, visual_json, aggregation):
    chart = data_page.add_chart(**{**BASE, "y_axis_var_aggregation_type": aggregation})
    function = visual_json(chart)["visual"]["query"]["queryState"]["Y"]["projections"][0][
        "field"]["Aggregation"]["Function"]
    assert function == AGGREGATION_CODES[aggregation]


def test_count_is_desktops_count(data_page, visual_json):
    # Desktop's Count menu item writes CountNonNull (5), queryRef CountNonNull(...), label "Count of ...";
    # recorded in tools/pbipgen/recordings/line_chart step 33. "Count" and "CountNonNull" write the same.
    projections = []
    for index, name in enumerate(("Count", "CountNonNull")):
        chart = data_page.add_chart(**{**BASE, "visual_id": f"count{index}", "y_axis_var_aggregation_type": name})
        projections.append(visual_json(chart)["visual"]["query"]["queryState"]["Y"]["projections"][0])
    assert projections[0] == projections[1]
    assert projections[0]["field"]["Aggregation"]["Function"] == 5
    assert projections[0]["queryRef"].startswith("CountNonNull(")
    assert projections[0]["nativeQueryRef"].startswith("Count of ")
