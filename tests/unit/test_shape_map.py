"""Unit tests for shape maps (_ShapeMap via Page.add_shape_map)."""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison

from pathlib import Path

import pytest

from conftest import read_json

GEOJSON = "2019_53_WA_Counties9467365124727016.json"
PALETTE = ["#111111", "#222222", "#333333"]


@pytest.fixture
def map_args(examples_data):
    return {"visual_id": "map", "data_source": "wa_bigfoot_by_county",
            "shape_file_path": str(examples_data / GEOJSON), "map_title": "Sightings",
            "location_var": "county", "color_var": "count", "color_palette": PALETTE,
            "height": 400, "width": 500, "x_position": 100, "y_position": 50,
            "add_legend": False}


PERCENTILE = {"percentile_bin_breaks": [0, 0.33, 0.66, 1], "filtering_var": "season"}
STATIC = {"static_bin_breaks": [0, 10, 20, 30]}


def _table_text(dashboard):
    return (Path(dashboard.tables_folder) / "wa_bigfoot_by_county.tmdl").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Argument validation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(("overrides", "error", "message"), [
    ({"color_palette": "#111111", **STATIC}, TypeError, "color_palette should be a list"),
    ({"percentile_bin_breaks": [0, 0.5, 1, 1]}, ValueError, "must provide a filtering_var"),
    ({"filtering_var": "season", **STATIC}, ValueError, "can't provide a filtering_var"),
    ({}, ValueError, "either static_bin_breaks or percentile_bin_breaks"),
    ({**STATIC, "percentile_bin_breaks": [0, 0.3, 0.6, 1], "filtering_var": "season"}, ValueError,
     "can't add static and percentile"),
    ({"static_bin_breaks": (0, 10, 20, 30)}, TypeError, "static_bin_breaks should be a list"),
    ({"static_bin_breaks": [0, 10, 20]}, ValueError, "one fewer colors"),
    ({"percentile_bin_breaks": (0, 0.3, 0.6, 1), "filtering_var": "season"}, TypeError,
     "percentile_bin_breaks should be a list"),
    ({"percentile_bin_breaks": [0, 0.5, 1], "filtering_var": "season"}, ValueError, "one fewer colors"),
])
def test_invalid_arguments(data_page, map_args, overrides, error, message):
    with pytest.raises(error, match=message):
        data_page.add_shape_map(**{**map_args, **overrides})


def test_percentiles_must_be_fractions(data_page, map_args):
    with pytest.raises(ValueError, match="between 0 and 1"):
        data_page.add_shape_map(**map_args, percentile_bin_breaks=[0, 20, 40, 100],
                                filtering_var="season")


def test_missing_dataset_raises(page, map_args):
    with pytest.raises(ValueError, match="dataset doesn't exist"):
        page.add_shape_map(**map_args, **PERCENTILE)


def test_missing_dataset_message_names_dataset(page, map_args):
    with pytest.raises(ValueError, match="The wa_bigfoot_by_county dataset"):
        page.add_shape_map(**map_args, **PERCENTILE)


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def test_map_visual(data_page, map_args, visual_json):
    data = visual_json(data_page.add_shape_map(**map_args, **STATIC))
    assert data["visual"]["visualType"] == "shapeMap"
    title = data["visual"]["visualContainerObjects"]["title"][0]["properties"]
    assert title["text"]["expr"]["Literal"]["Value"] == "'Sightings'"


def test_shape_file_is_copied_and_registered(data_dashboard, map_args):
    data_dashboard.new_page("Map").add_shape_map(**map_args, **STATIC)
    assert (Path(data_dashboard.registered_resources_folder) / GEOJSON).is_file()
    report = read_json(data_dashboard.report_json_path)
    package = next(p for p in report["resourcePackages"] if p["name"] == "RegisteredResources")
    assert GEOJSON in [i["name"] for i in package["items"]]


def test_shape_file_is_registered_once(data_dashboard, map_args):
    page = data_dashboard.new_page("Maps")
    page.add_shape_map(**map_args, **STATIC)
    page.add_shape_map(**{**map_args, "visual_id": "map2"}, **STATIC)
    assert (Path(data_dashboard.registered_resources_folder) / GEOJSON).is_file()
    report = read_json(data_dashboard.report_json_path)
    items = [i["name"] for p in report["resourcePackages"] if p["name"] == "RegisteredResources"
             for i in p["items"]]
    assert items.count(GEOJSON) == 1


def test_percentile_map_adds_measures(data_dashboard, map_args):
    data_dashboard.new_page("Map").add_shape_map(**map_args, **PERCENTILE)
    text = _table_text(data_dashboard)
    for name in ("'Measure Value'", "'Bin Assignment Measure'", "'Bin 1 Range'", "'Bin 3 Range'",
                 "'Empty Bin'", "'33 percentile'", "'66 percentile'", "'100 percentile'"):
        assert f"measure {name}" in text
    assert "'Bin 4 Range'" not in text


def test_percentiles_are_taken_per_location(data_dashboard, map_args):
    # Bug 28 option B: bins must match [Measure Value], one value per county,
    # even when no season is selected and each county has several rows.
    data_dashboard.new_page("Map").add_shape_map(**map_args, **PERCENTILE)
    text = _table_text(data_dashboard)
    assert ("PERCENTILEX.INC ( VALUES ( 'wa_bigfoot_by_county'[county] ), [Measure Value], 0.33 ), "
            "REMOVEFILTERS ( 'wa_bigfoot_by_county'[county] )") in text
    assert "PERCENTILE.INC" not in text


def test_static_map_adds_no_measures(data_dashboard, map_args):
    data_dashboard.new_page("Map").add_shape_map(**map_args, **STATIC)
    assert "measure " not in _table_text(data_dashboard)


def test_percentile_map_adds_season_slicer(data_dashboard, map_args):
    page = data_dashboard.new_page("Map")
    page.add_shape_map(**map_args, **PERCENTILE)
    assert (Path(page.visuals_folder) / "season_slicer" / "visual.json").is_file()


def test_percentile_legend(data_dashboard, map_args):
    page = data_dashboard.new_page("Map")
    page.add_shape_map(**{**map_args, "add_legend": True}, **PERCENTILE)
    visuals = Path(page.visuals_folder)
    group = read_json(visuals / "map_legend_box" / "visual.json")
    assert "visualGroup" in group
    assert group["position"]["width"] == pytest.approx(500 * 0.8)
    for i in range(1, 4):
        card = read_json(visuals / f"map_legend_box{i}" / "visual.json")
        assert card["parentGroupName"] == "map_legend_box"
        measure = card["visual"]["query"]["queryState"]["Values"]["projections"][0]["field"]["Measure"]
        assert measure["Property"] == f"Bin {i} Range"


def test_static_legend(data_page, map_args):
    data_page.add_shape_map(**{**map_args, "add_legend": True}, **STATIC)


def test_data_filtering_condition(data_dashboard, map_args):
    shape_map = data_dashboard.new_page("Map").add_shape_map(**map_args, **STATIC)
    shape_map._add_bin_measures(  # pylint: disable=protected-access
        dataset_name="wa_bigfoot_by_county", color_var="count", location_var="county",
        percentile_bin_breaks=[0, 0.5, 1], data_filtering_condition={"season": "Summer"})
    text = _table_text(data_dashboard)
    assert "'wa_bigfoot_by_county'[season] == \"Summer\"" in text
    # The filter limits both the summed values and the set of counties ranked.
    assert ("REMOVEFILTERS ( 'wa_bigfoot_by_county'[county] ), "
            "'wa_bigfoot_by_county'[season] == \"Summer\" )") in text


@pytest.mark.parametrize("condition", [["season", "Summer"], {"a": 1, "b": 2}, {1: "x"}])
def test_bad_data_filtering_condition(data_dashboard, map_args, condition):
    shape_map = data_dashboard.new_page("Map").add_shape_map(**map_args, **STATIC)
    with pytest.raises(TypeError, match="data_filtering_condition"):
        shape_map._add_bin_measures(  # pylint: disable=protected-access
            dataset_name="wa_bigfoot_by_county", color_var="count", location_var="county",
            percentile_bin_breaks=[0, 0.5, 1], data_filtering_condition=condition)
