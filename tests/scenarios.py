"""Small dashboards that each exercise one powerbpy feature.

Each scenario builds a real .pbip project. The integration tests run every
check in :mod:`pbi_checks` against every scenario, so a new feature only needs
a new scenario here to get schema, TMDL and cross-reference coverage.
"""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison

import shutil
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from powerbpy import Dashboard

import known_bugs
from test_script_prod import build_test_dashboard

EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "examples" / "data"

COLONY = "colony.csv"
BIGFOOT = "wa_bigfoot_by_county.csv"
SALES = "sales_final_dataset.csv"
IMAGE = "Taipei_skyline_at_sunset_20150607.jpg"
GEOJSON = "2019_53_WA_Counties9467365124727016.json"
MAP_COLORS = ["#efb5b9", "#e68f96", "#de6a73", "#a1343c", "#6b2328"]


@dataclass
class Scenario:
    """A named dashboard builder plus the known bugs it triggers."""

    name: str
    build: callable
    uses_datetable: bool = False
    uses_text_columns: bool = False
    xfail_checks: dict = field(default_factory=dict)
    build_bug: str = None  # known bug that makes the build itself fail

    def known_failures(self):
        """Return ``{check_name: reason}`` for checks expected to fail."""
        failures = {"logical_ids": known_bugs.SM_PLATFORM}
        if self.uses_datetable:
            failures["model_refs"] = known_bugs.DATETABLE_NAME
            failures["diagram_layout"] = known_bugs.DATETABLE_NAME
        if self.uses_text_columns and known_bugs.PANDAS_3:
            failures["field_references"] = known_bugs.PANDAS3_TEXT_COLUMNS
        failures.update(self.xfail_checks)
        return failures


def copy_examples(root):
    """Copy the example data into ``root/examples/data`` and return it."""
    target = Path(root) / "examples" / "data"
    shutil.copytree(EXAMPLES_DIR, target)
    return target


def _new(project):
    return Dashboard.create(str(project))


def _with_csv(project, data, *names):
    dashboard = _new(project)
    for name in names:
        dashboard.add_local_csv(data_path=str(data / name))
    return dashboard


# ---------------------------------------------------------------------------
# Builders: build(project_path, data_dir) -> None
# ---------------------------------------------------------------------------

def build_empty(project, data):
    _new(project)


def build_titled_page(project, data):
    _new(project).new_page("Overview", title="A title", subtitle="A subtitle")


def build_text_box(project, data):
    page = _new(project).new_page("Text")
    page.add_text_box(text="Hello", visual_id="hello", height=60, width=300,
                      x_position=10, y_position=10, font_size=18,
                      font_color="#123456", background_color="#EEEEEE",
                      background_color_alpha=20, fill_color="#FF0000", fill_color_alpha=50)


def build_buttons(project, data):
    dashboard = _new(project)
    page1 = dashboard.new_page("One")
    dashboard.new_page("Two")
    page1.add_button(label="Web", visual_id="web", height=40, width=120,
                     x_position=10, y_position=10, url_link="https://example.com/")
    page1.add_button(label="Next", visual_id="next", height=40, width=120,
                     x_position=10, y_position=60, page_navigation_link="page2",
                     background_color="#FFFF00", background_color_alpha=10)


def build_shapes(project, data):
    page = _new(project).new_page("Shapes")
    for i, shape in enumerate(["rectangle", "oval", "arrow", "triangle"]):
        page.add_shape(visual_id=f"shape_{shape}", shape_type=shape,
                       x_position=10 + i * 210, y_position=10, height=100, width=200,
                       border_color="#F130F0", border_width=3, fill_color="#00FF00",
                       fill_color_alpha=25, shape_rotation_angle=i * 45)


def make_chart_builder(chart_type, aggregation="Sum"):
    def build(project, data):
        page = _with_csv(project, data, COLONY).new_page("Chart")
        page.add_chart(visual_id="chart", chart_type=chart_type, data_source="colony",
                       chart_title="Colonies", x_axis_title="Year", y_axis_title="Lost",
                       x_axis_var="year", y_axis_var="colony_lost",
                       y_axis_var_aggregation_type=aggregation,
                       x_position=10, y_position=10, height=400, width=600)
    return build


def build_table(project, data):
    page = _with_csv(project, data, SALES).new_page("Table")
    page.add_table(visual_id="table", data_source="sales_final_dataset",
                   variables=["Name", "Sales First 180 Days", "Starting Size"],
                   x_position=0, y_position=0, height=400, width=600,
                   add_totals_row=True, table_title="Sales", table_title_font_size=14)


def build_slicer(project, data):
    page = _with_csv(project, data, BIGFOOT).new_page("Slicer")
    page.add_slicer(data_source="wa_bigfoot_by_county", column_name="season",
                    visual_id="season", height=300, width=160, x_position=0,
                    y_position=0, title="Season", background_color="#FFFFFF")


def build_card_from_custom_tmdl(project, data):
    dashboard = _with_csv(project, data, BIGFOOT)
    tmdl_path = Path(project).parent / "metrics.tmdl"
    tmdl_path.write_text(
        "table metrics\n"
        f"\tlineageTag: {uuid.uuid4()}\n\n"
        "\tcolumn Dummy\n"
        "\t\tdataType: int64\n"
        f"\t\tlineageTag: {uuid.uuid4()}\n"
        "\t\tsummarizeBy: none\n"
        "\t\tsourceColumn: Dummy\n\n"
        "\tmeasure 'Total Sightings' = SUM(wa_bigfoot_by_county[count])\n"
        f"\t\tlineageTag: {uuid.uuid4()}\n\n"
        "\tpartition metrics = m\n"
        "\t\tmode: import\n"
        "\t\tsource =\n"
        "\t\t\t\tlet\n"
        '\t\t\t\t\tSource = #table({"Dummy"}, {{1}})\n'
        "\t\t\t\tin\n"
        "\t\t\t\t\tSource\n",
        encoding="utf-8",
    )
    dashboard.add_tmdl(data_path=str(tmdl_path), add_default_datetable=False)
    page = dashboard.new_page("Card")
    page.add_card(data_source="metrics", measure_name="Total Sightings", visual_id="card",
                  height=100, width=200, x_position=10, y_position=10,
                  card_title="Sightings", font_size=20, background_color="#FFFFFF")


def build_datetable(project, data):
    _new(project).add_tmdl(data_path=None, add_default_datetable=True)


def build_datetable_after_csv(project, data):
    _with_csv(project, data, COLONY).add_tmdl(data_path=None, add_default_datetable=True)


def build_card_on_map_measure(project, data):
    page = _with_csv(project, data, BIGFOOT).new_page("Card")
    page.add_shape_map(visual_id="map", data_source="wa_bigfoot_by_county",
                       shape_file_path=str(data / GEOJSON), map_title="Sightings",
                       location_var="county", color_var="count", color_palette=MAP_COLORS,
                       percentile_bin_breaks=[0, 0.2, 0.4, 0.6, 0.8, 1], filtering_var="season",
                       height=500, width=800, x_position=200, y_position=100, add_legend=False)
    page.add_card(data_source="wa_bigfoot_by_county", measure_name="Measure Value",
                  visual_id="card", height=100, width=180, x_position=10, y_position=10,
                  card_title="Total", font_size=20, background_color="#FFFFFF")


def make_sankey_builder(link_colors):
    def build(project, data):
        page = _with_csv(project, data, SALES).new_page("Sankey")
        page.add_sanky_chart(visual_id="sankey", data_source="sales_final_dataset",
                             chart_title="Sizes", starting_var="Starting Size",
                             starting_var_values=["Large", "Medium", "Small"],
                             ending_var="Ending Size", ending_var_values=["Large", "Small"],
                             values_from_var="Name", link_colors=link_colors,
                             x_position=0, y_position=0, height=500, width=600)
    return build


def make_map_builder(*, percentile, add_legend):
    def build(project, data):
        page = _with_csv(project, data, BIGFOOT).new_page("Map")
        bins = {"percentile_bin_breaks": [0, 0.2, 0.4, 0.6, 0.8, 1], "filtering_var": "season"} \
            if percentile else {"static_bin_breaks": [0, 15.4, 30.8, 46.2, 61.6, 77.0]}
        page.add_shape_map(visual_id="map", data_source="wa_bigfoot_by_county",
                           shape_file_path=str(data / GEOJSON), map_title="Sightings",
                           location_var="county", color_var="count", color_palette=MAP_COLORS,
                           height=500, width=800, x_position=200, y_position=100,
                           add_legend=add_legend, **bins)
    return build


def build_background_image(project, data):
    dashboard = _new(project)
    for name in ("One", "Two"):
        dashboard.new_page(name).add_background_image(str(data / IMAGE), alpha=30,
                                                      scaling_method="Fill")


def build_many_pages(project, data):
    dashboard = _new(project)
    for i in range(12):
        dashboard.new_page(f"Page {i + 1}", title=f"Title {i + 1}")


def build_load_and_edit(project, data):
    dashboard = _new(project)
    dashboard.new_page("First")
    reloaded = Dashboard.load(str(project))
    reloaded.new_page("Second")
    reloaded.load_page("page1").add_text_box(text="Added after reload", visual_id="later",
                                             height=50, width=200, x_position=0, y_position=0)


def build_unicode_text(project, data):
    page = _new(project).new_page("Café ☕ 日本語", title="Ünïcødé “quotes” & <tags>")
    page.add_text_box(text='Double "quotes" are fine', visual_id="dq", height=50,
                      width=300, x_position=0, y_position=200)


def build_apostrophe_text(project, data):
    page = _new(project).new_page("Apostrophes")
    page.add_button(label="Don't click", visual_id="btn", height=40, width=120,
                    x_position=0, y_position=0, alt_text="It's a button")


def build_csv_with_space_in_name(project, data):
    spaced = Path(project).parent / "my data.csv"
    spaced.write_text("year,value\n2020,1\n2021,2\n", encoding="utf-8")
    _new(project).add_local_csv(data_path=str(spaced))


def build_full(project, data):
    build_test_dashboard(str(project), data_dir=str(data))


SCENARIOS = [
    Scenario("empty", build_empty),
    Scenario("titled_page", build_titled_page),
    Scenario("text_box", build_text_box),
    Scenario("buttons", build_buttons),
    Scenario("shapes", build_shapes),
    *[
        Scenario(f"chart_{chart}", make_chart_builder(chart))
        for chart in ("columnChart", "barChart", "clusteredColumnChart", "clusteredBarChart",
                      "lineChart", "areaChart", "pieChart", "donutChart")
    ],
    Scenario("table", build_table, uses_text_columns=True),
    Scenario("slicer", build_slicer, uses_text_columns=True),
    Scenario("card_custom_tmdl", build_card_from_custom_tmdl,
             build_bug=known_bugs.CUSTOM_TMDL_MOVED),
    Scenario("card_on_map_measure", build_card_on_map_measure, uses_text_columns=True),
    Scenario("datetable_alone", build_datetable, uses_datetable=True,
             build_bug=known_bugs.DATETABLE_NEEDS_TABLES_FOLDER),
    Scenario("datetable_after_csv", build_datetable_after_csv, uses_datetable=True),
    Scenario("sankey_default_colors", make_sankey_builder(None), uses_text_columns=True),
    Scenario("sankey_custom_colors",
             make_sankey_builder(["#CF3517", "#CF3517", "#E3EF3A", "#EA138980", "#26A115", "#26A115"]),
             uses_text_columns=True),
    Scenario("map_static_no_legend", make_map_builder(percentile=False, add_legend=False),
             uses_text_columns=True),
    Scenario("map_static_legend", make_map_builder(percentile=False, add_legend=True),
             uses_text_columns=True, build_bug=known_bugs.STATIC_MAP_LEGEND),
    Scenario("map_percentile_legend", make_map_builder(percentile=True, add_legend=True),
             uses_text_columns=True),
    Scenario("background_image", build_background_image),
    Scenario("many_pages", build_many_pages),
    Scenario("load_and_edit", build_load_and_edit),
    Scenario("unicode_text", build_unicode_text),
    Scenario("apostrophe_text", build_apostrophe_text,
             xfail_checks={"literals": known_bugs.LITERAL_QUOTES}),
    Scenario("csv_space_in_name", build_csv_with_space_in_name,
             xfail_checks={"tmdl_syntax": known_bugs.UNQUOTED_TABLE_NAME,
                           "model_refs": known_bugs.UNQUOTED_TABLE_NAME}),
    Scenario("full_test_dashboard", build_full, uses_datetable=True, uses_text_columns=True),
]

SCENARIOS_BY_NAME = {s.name: s for s in SCENARIOS}


def build_scenario(scenario, root):
    """Build ``scenario`` under ``root`` and return the project folder."""
    root = Path(root)
    data = copy_examples(root)
    project = root / scenario.name
    scenario.build(project, data)
    return project
