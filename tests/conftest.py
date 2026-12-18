"""Shared pytest fixtures for the powerbpy test suite."""

# pylint: disable=redefined-outer-name

import json
from pathlib import Path

import pytest

from powerbpy import Dashboard

from scenarios import SCENARIOS_BY_NAME, build_scenario, copy_examples

TESTS_DIR = Path(__file__).parent
FOLDER_MARKERS = {"unit", "integration", "desktop", "service"}


def pytest_addoption(parser):
    """Add ``--update-snapshots`` for rewriting golden files."""
    parser.addoption(
        "--update-snapshots",
        action="store_true",
        default=False,
        help="Rewrite tests/snapshots from the current output instead of comparing.",
    )


def pytest_collection_modifyitems(items):
    """Mark each test with the name of its top-level folder (unit, integration...)."""
    for item in items:
        try:
            folder = Path(item.path).relative_to(TESTS_DIR).parts[0]
        except ValueError:
            continue
        if folder in FOLDER_MARKERS:
            item.add_marker(getattr(pytest.mark, folder))


# ---------------------------------------------------------------------------
# Building blocks
# ---------------------------------------------------------------------------

@pytest.fixture
def examples_data(tmp_path):
    """A private copy of examples/data, so tests can't modify the real files."""
    return copy_examples(tmp_path)


@pytest.fixture
def make_dashboard(tmp_path):
    """Factory that creates a new, empty dashboard inside tmp_path."""

    def _make(name="test_dashboard"):
        return Dashboard.create(str(tmp_path / name))

    return _make


@pytest.fixture
def dashboard(make_dashboard):
    """A new, empty dashboard."""
    return make_dashboard()


@pytest.fixture
def page(dashboard):
    """A dashboard with a single page; returns the page."""
    return dashboard.new_page("Page One")


@pytest.fixture
def data_dashboard(dashboard, examples_data):
    """A dashboard with the three example CSV files loaded."""
    for name in ("colony.csv", "wa_bigfoot_by_county.csv", "sales_final_dataset.csv"):
        dashboard.add_local_csv(data_path=str(examples_data / name))
    return dashboard


@pytest.fixture
def data_page(data_dashboard):
    """A page on a dashboard that has the example CSV files loaded."""
    return data_dashboard.new_page("Data Page")


# ---------------------------------------------------------------------------
# Reading generated files
# ---------------------------------------------------------------------------

def read_json(path):
    """Load a JSON file written by powerbpy."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


@pytest.fixture
def visual_json():
    """Return the parsed visual.json for a visual object."""

    def _load(visual):
        return read_json(visual.visual_json_path)

    return _load


@pytest.fixture
def page_json():
    """Return the parsed page.json for a page object."""

    def _load(page):
        return read_json(page.page_json_path)

    return _load


# ---------------------------------------------------------------------------
# Scenario projects (built once per test session)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def built_scenario(tmp_path_factory):
    """Build a named scenario once per session and return its project folder."""
    cache = {}

    def _get(name):
        if name not in cache:
            root = tmp_path_factory.mktemp(name)
            cache[name] = build_scenario(SCENARIOS_BY_NAME[name], root)
        return cache[name]

    return _get
