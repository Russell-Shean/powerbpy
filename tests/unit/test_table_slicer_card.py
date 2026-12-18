"""Unit tests for tables, slicers and cards."""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison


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


def test_slicer_starts_with_nothing_selected(data_page, visual_json):
    """No filter by default, so every visual the slicer filters shows all data (bug 28)."""
    general = visual_json(data_page.add_slicer(**SLICER))["visual"]["objects"]["general"][0]
    assert "filter" not in general["properties"]
    assert literal(general["properties"]["orientation"]) == "1D"


def test_slicer_default_value(data_page, visual_json):
    general = visual_json(data_page.add_slicer(**SLICER, default_value="Fall"))["visual"]["objects"]["general"][0]
    filt = general["properties"]["filter"]["filter"]
    assert filt["From"][0]["Entity"] == "wa_bigfoot_by_county"
    condition = filt["Where"][0]["Condition"]["In"]
    assert condition["Expressions"][0]["Column"]["Property"] == "season"
    assert condition["Values"] == [[{"Literal": {"Value": "'Fall'"}}]]


def test_slicer_default_value_is_escaped(data_page, visual_json):
    general = visual_json(data_page.add_slicer(**SLICER, default_value="Rock 'n' roll"))["visual"]["objects"]["general"][0]
    value = general["properties"]["filter"]["filter"]["Where"][0]["Condition"]["In"]["Values"][0][0]
    assert value["Literal"]["Value"] == "'Rock ''n'' roll'"


def test_map_slicer_starts_with_nothing_selected(data_dashboard, examples_data, visual_json):
    page = data_dashboard.new_page("Map")
    page.add_shape_map(visual_id="map", data_source="wa_bigfoot_by_county",
                       shape_file_path=str(examples_data / "2019_53_WA_Counties9467365124727016.json"),
                       map_title="m", location_var="county", color_var="count",
                       color_palette=["#111111", "#222222"], percentile_bin_breaks=[0, 0.5, 1],
                       filtering_var="season", height=300, width=400, x_position=200,
                       y_position=0, add_legend=False)
    slicer = next(v for v in page.visuals if v.visual_id == "season_slicer")
    assert "filter" not in visual_json(slicer)["visual"]["objects"]["general"][0]["properties"]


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
