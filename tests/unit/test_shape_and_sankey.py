"""Unit tests for shapes and Sankey charts."""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison

import pytest

SHAPE = {"visual_id": "shape", "shape_type": "arrow", "x_position": 0, "y_position": 0,
         "height": 100, "width": 200}

SANKEY = {"visual_id": "sankey", "data_source": "sales_final_dataset", "visual_title": "Sizes",
          "starting_var": "Starting Size", "starting_var_values": ["Large", "Medium", "Small"],
          "ending_var": "Ending Size", "ending_var_values": ["Large", "Small"],
          "values_from_var": "Name", "x_position": 0, "y_position": 0, "height": 400, "width": 500}


def literal(node):
    return node["expr"]["Literal"]["Value"]


# ---------------------------------------------------------------------------
# Shapes
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("shape_type", ["rectangle", "oval", "arrow", "triangle"])
def test_shape_type(page, visual_json, shape_type):
    data = visual_json(page.add_shape(**{**SHAPE, "shape_type": shape_type}))
    assert data["visual"]["visualType"] == "shape"
    assert data["$schema"].endswith("/visualContainer/2.4.0/schema.json")
    assert literal(data["visual"]["objects"]["shape"][0]["properties"]["tileShape"]) == f"'{shape_type}'"


def test_shape_defaults(page, visual_json):
    objects = visual_json(page.add_shape(**SHAPE))["visual"]["objects"]
    assert literal(objects["rotation"][0]["properties"]["shapeAngle"]) == "0L"
    assert literal(objects["fill"][0]["properties"]["fillColor"]["solid"]["color"]) == "'#4A90E2'"
    outline = objects["outline"][0]["properties"]
    assert literal(outline["lineColor"]["solid"]["color"]) == "'#2323ba'"
    assert literal(outline["weight"]) == "1D"


def test_shape_custom_style(page, visual_json):
    shape = page.add_shape(**SHAPE, shape_rotation_angle=45, fill_color="#FFFF00",
                           fill_color_alpha=30, border_color="#F130F0", border_width=19)
    objects = visual_json(shape)["visual"]["objects"]
    assert literal(objects["rotation"][0]["properties"]["shapeAngle"]) == "45L"
    fill = objects["fill"][0]["properties"]
    assert literal(fill["fillColor"]["solid"]["color"]) == "'#FFFF00'"
    assert literal(fill["transparency"]) == "30D"
    outline = objects["outline"][0]["properties"]
    assert literal(outline["lineColor"]["solid"]["color"]) == "'#F130F0'"
    assert literal(outline["weight"]) == "19D"


# ---------------------------------------------------------------------------
# Sankey charts
# ---------------------------------------------------------------------------

def test_sankey_type_and_query(data_page, visual_json):
    visual = visual_json(data_page.add_sankey_chart(**SANKEY))["visual"]
    assert visual["visualType"] == "sankey02300D1BE6F5427989F3DE31CCA9E0F32020"
    query = visual["query"]["queryState"]
    assert query["Source"]["projections"][0]["field"]["Column"]["Property"] == "Starting Size"
    assert query["Destination"]["projections"][0]["field"]["Column"]["Property"] == "Ending Size"


def test_sankey_has_one_link_per_pair(data_page, visual_json):
    links = visual_json(data_page.add_sankey_chart(**SANKEY))["visual"]["objects"]["links"]
    assert len(links) == 3 * 2
    pairs = []
    for link in links:
        scopes = [d["scopeId"]["Comparison"] for d in link["selector"]["data"]]
        assert [s["Left"]["Column"]["Property"] for s in scopes] == ["Starting Size", "Ending Size"]
        pairs.append(tuple(s["Right"]["Literal"]["Value"] for s in scopes))
    assert pairs == [(f"'{a}'", f"'{b}'") for a in ["Large", "Medium", "Small"] for b in ["Large", "Small"]]


def test_sankey_custom_link_colors(data_page, visual_json):
    colors = ["#000001", "#000002", "#000003", "#000004", "#000005", "#000006"]
    links = visual_json(data_page.add_sankey_chart(**SANKEY, link_colors=colors))["visual"]["objects"]["links"]
    assert [literal(link["properties"]["fill"]["solid"]["color"]) for link in links] == [f"'{c}'" for c in colors]


def test_sankey_default_colors_use_theme(data_page, visual_json):
    """Every link leaving the same starting value gets the same theme colour,
    also when there are more starting values than ending values."""
    links = visual_json(data_page.add_sankey_chart(**SANKEY))["visual"]["objects"]["links"]
    color_ids = [link["properties"]["fill"]["solid"]["color"]["expr"]["ThemeDataColor"]["ColorId"]
                 for link in links]
    assert color_ids == [2, 2, 3, 3, 4, 4]


def test_sankey_formatting_objects(data_page, visual_json):
    """Node width is in "nodes" (as in the visual's capabilities.json), and
    the cycle settings are kept rather than overwritten."""
    objects = visual_json(data_page.add_sankey_chart(**SANKEY))["visual"]["objects"]
    assert literal(objects["nodes"][0]["properties"]["nodesWidth"]) == "10D"
    cycles = objects["cyclesLinks"][0]["properties"]
    assert literal(cycles["drawCycles"]) == "0D"
    assert literal(cycles["selfLinksWeight"]) == "false"
    assert "nodesWidth" not in cycles


def test_sanky_alias_and_chart_title_still_work(data_page, visual_json):
    old_args = {**SANKEY, "chart_title": SANKEY["visual_title"], "chart_title_font_size": 21}
    del old_args["visual_title"]
    with pytest.warns(DeprecationWarning) as caught:
        data = visual_json(data_page.add_sanky_chart(**old_args))
    assert {str(w.message).split(" ", maxsplit=1)[0] for w in caught} == {"add_sanky_chart()", "chart_title", "chart_title_font_size"}
    title = data["visual"]["visualContainerObjects"]["title"][0]["properties"]
    assert literal(title["text"]) == "'Sizes'"
    assert literal(title["fontSize"]) == "21D"


def test_sankey_title_given_twice_raises(data_page):
    with pytest.raises(TypeError, match="not both"):
        data_page.add_sankey_chart(**SANKEY, chart_title="Other")


def test_sankey_wrong_color_count_raises(data_page):
    with pytest.raises(ValueError, match="number of link colors"):
        data_page.add_sankey_chart(**SANKEY, link_colors=["#000000"])


def test_sankey_can_be_retried_after_error(data_page):
    with pytest.raises(ValueError):
        data_page.add_sankey_chart(**SANKEY, link_colors=["#000000"])
    data_page.add_sankey_chart(**SANKEY)


def test_sankey_title_font_size(data_page, visual_json):
    title = visual_json(data_page.add_sankey_chart(**SANKEY, visual_title_font_size=21))[
        "visual"]["visualContainerObjects"]["title"][0]["properties"]
    assert literal(title["fontSize"]) == "21D"
