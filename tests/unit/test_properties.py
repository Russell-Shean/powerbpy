"""Property-based tests: random valid input must always produce valid files."""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison
# pylint: disable=no-value-for-parameter, too-many-arguments, too-many-positional-arguments

import tempfile
from contextlib import contextmanager
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from powerbpy import Dashboard

import known_bugs
import pbi_checks

SETTINGS = settings(max_examples=25, deadline=None,
                    suppress_health_check=[HealthCheck.too_slow])

visual_ids = st.from_regex(r"[A-Za-z][A-Za-z0-9_]{0,30}", fullmatch=True)
sizes = st.integers(min_value=1, max_value=1280)
positions = st.integers(min_value=0, max_value=1280)
colors = st.from_regex(r"#[0-9A-Fa-f]{6}", fullmatch=True)
# Text without apostrophes (apostrophes are a known bug, tested separately)
safe_text = st.text(alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="'"),
                    max_size=60)


@contextmanager
def new_page():
    """Yield a page on a throwaway dashboard that is deleted afterwards."""
    with tempfile.TemporaryDirectory(prefix="powerbpy-prop-") as folder:
        yield Dashboard.create(str(Path(folder) / "dash")).new_page("Page")


@SETTINGS
@given(visual_id=visual_ids, text=safe_text, height=sizes, width=sizes, x=positions, y=positions,
       font_size=st.integers(min_value=1, max_value=200), color=colors)
def test_any_text_box_matches_schema(visual_id, text, height, width, x, y, font_size, color):
    with new_page() as page:
        text_box = page.add_text_box(text=text, visual_id=visual_id, height=height, width=width,
                                     x_position=x, y_position=y, font_size=font_size,
                                     font_color=color, background_color=color)
        assert pbi_checks.check_file_schema(text_box.visual_json_path) == []


@SETTINGS
@given(label=safe_text, color=colors, alpha=st.integers(min_value=0, max_value=100),
       height=sizes, width=sizes)
def test_any_button_matches_schema_and_has_valid_literals(label, color, alpha, height, width):
    with new_page() as page:
        button = page.add_button(label=label, visual_id="btn", height=height, width=width,
                                 x_position=0, y_position=0, background_color=color,
                                 background_color_alpha=alpha)
        assert pbi_checks.check_file_schema(button.visual_json_path) == []
        assert pbi_checks.check_literals(page.dashboard.project_folder_path) == []


@SETTINGS
@given(shape=st.sampled_from(["rectangle", "oval", "arrow", "triangle", "line"]),
       angle=st.integers(min_value=0, max_value=359), border=st.integers(min_value=0, max_value=50),
       fill=colors, alpha=st.integers(min_value=0, max_value=100))
def test_any_shape_matches_schema(shape, angle, border, fill, alpha):
    with new_page() as page:
        shape_visual = page.add_shape(visual_id="s", shape_type=shape, x_position=0,
                                      y_position=0, height=50, width=50,
                                      shape_rotation_angle=angle, border_width=border,
                                      fill_color=fill, fill_color_alpha=alpha)
        assert pbi_checks.check_file_schema(shape_visual.visual_json_path) == []


@SETTINGS
@given(names=st.lists(safe_text.filter(str.strip), min_size=1, max_size=8))
def test_any_page_names_keep_pages_consistent(names):
    with new_page() as page:
        for name in names:
            page.dashboard.new_page(name)
        project = page.dashboard.project_folder_path
        assert pbi_checks.check_pages(project) == []
        assert pbi_checks.check_json_schemas(project) == []


@pytest.mark.parametrize("bad_color", ["red", "#12345", "#GGGGGG", "123456"])
@known_bugs.xfail(known_bugs.COLOR_NOT_VALIDATED)
def test_invalid_colors_are_rejected(page, bad_color):
    with pytest.raises(ValueError):
        page.add_text_box(text="x", visual_id="tb", height=10, width=10, x_position=0,
                          y_position=0, font_color=bad_color)
