"""Unit tests for tables, slicers and cards."""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison

import known_bugs

TABLE = {"visual_id": "table", "data_source": "sales_final_dataset",
         "variables": ["Name", "Sales First 180 Days", "Starting Size"],
         "x_position": 0, "y_position": 0, "height": 300, "width": 500}


def literal(node):
    return node["expr"]["Literal"]["Value"]


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------

def test_table_type_and_schema(data_page, visual_json):
    data = visual_json(data_page.add_table(**TABLE))
    assert data["visual"]["visualType"] == "tableEx"
    assert data["$schema"].endswith("/visualContainer/2.3.0/schema.json")


def test_table_columns_in_order(data_page, visual_json):
    projections = visual_json(data_page.add_table(**TABLE))["visual"]["query"]["queryState"][
        "Values"]["projections"]
    assert [p["field"]["Column"]["Property"] for p in projections] == TABLE["variables"]
    assert projections[1]["queryRef"] == "sales_final_dataset.Sales First 180 Days"


def test_table_totals_off_by_default(data_page, visual_json):
    total = visual_json(data_page.add_table(**TABLE))["visual"]["objects"]["total"][0]
    assert literal(total["properties"]["totals"]) == "false"


def test_table_totals_on(data_page, visual_json):
    total = visual_json(data_page.add_table(**TABLE, add_totals_row=True))["visual"]["objects"]["total"][0]
    assert literal(total["properties"]["totals"]) == "true"


def test_table_title(data_page, visual_json):
    data = visual_json(data_page.add_table(**TABLE, table_title="Sales", table_title_font_size=18))
    title = data["visual"]["visualContainerObjects"]["title"][0]["properties"]
    assert literal(title["text"]) == "'Sales'"
    assert literal(title["fontSize"]) == "18D"


@known_bugs.xfail(known_bugs.COLUMN_WIDTHS_IGNORED)
def test_table_column_widths(data_page, visual_json):
    data = visual_json(data_page.add_table(**TABLE, column_widths={"Name": 150}))
    widths = data["visual"]["objects"]["columnWidth"]
    assert widths, "column_widths was ignored"
    assert widths[0]["selector"]["metadata"] == "sales_final_dataset.Name"


# ---------------------------------------------------------------------------
# Slicers
# ---------------------------------------------------------------------------

SLICER = {"data_source": "wa_bigfoot_by_county", "column_name": "season", "visual_id": "slicer",
          "height": 200, "width": 150, "x_position": 0, "y_position": 0}


def test_slicer(data_page, visual_json):
    visual = visual_json(data_page.add_slicer(**SLICER, title="Season"))["visual"]
    assert visual["visualType"] == "slicer"
    projection = visual["query"]["queryState"]["Values"]["projections"][0]
    assert projection["field"]["Column"]["Property"] == "season"
    assert projection["queryRef"] == "wa_bigfoot_by_county.season"
    assert literal(visual["objects"]["data"][0]["properties"]["mode"]) == "'Basic'"
    assert literal(visual["visualContainerObjects"]["title"][0]["properties"]["text"]) == "'Season'"


def test_slicer_filter_uses_column(data_page, visual_json):
    general = visual_json(data_page.add_slicer(**SLICER))["visual"]["objects"]["general"][0]
    filt = general["properties"]["filter"]["filter"]
    assert filt["From"][0]["Entity"] == "wa_bigfoot_by_county"
    expression = filt["Where"][0]["Condition"]["In"]["Expressions"][0]["Column"]
    assert expression["Property"] == "season"


# ---------------------------------------------------------------------------
# Cards
# ---------------------------------------------------------------------------

CARD = {"data_source": "wa_bigfoot_by_county", "measure_name": "Total", "visual_id": "card",
        "height": 100, "width": 150, "x_position": 0, "y_position": 0}


def test_card(page, visual_json):
    visual = visual_json(page.add_card(**CARD, card_title="Count", font_size=20,
                                       font_color="#112233"))["visual"]
    assert visual["visualType"] == "card"
    projection = visual["query"]["queryState"]["Values"]["projections"][0]
    assert projection["field"]["Measure"]["Property"] == "Total"
    assert projection["queryRef"] == "wa_bigfoot_by_county.Total"
    labels = visual["objects"]["labels"][0]["properties"]
    assert literal(labels["fontSize"]) == "20D"
    assert literal(labels["color"]["solid"]["color"]) == "'#112233'"
    assert literal(labels["bold"]) == "true"
    assert literal(visual["visualContainerObjects"]["visualHeader"][0]["properties"]["show"]) == "false"
    assert literal(visual["objects"]["categoryLabels"][0]["properties"]["show"]) == "false"
