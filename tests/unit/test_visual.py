"""Unit tests for the shared _Visual base class."""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison

import os

import pytest

from powerbpy.visual import _Visual

BASE = {"visual_id": "v", "height": 100, "width": 200, "x_position": 10, "y_position": 20}


def make(page, **overrides):
    return _Visual(page, **{**BASE, **overrides})


def test_nothing_is_written_until_save(page):
    visual = make(page)
    assert not os.path.exists(visual.new_visual_folder)
    visual._save()  # pylint: disable=protected-access
    assert os.path.isfile(visual.visual_json_path)
    assert visual.visual_json_path.endswith(os.path.join("v", "visual.json"))


def test_duplicate_visual_id_raises(page):
    make(page)._save()  # pylint: disable=protected-access
    with pytest.raises(ValueError, match="already exists"):
        make(page)


def test_duplicate_detected_at_save(page):
    first, second = make(page), make(page)
    first._save()  # pylint: disable=protected-access
    with pytest.raises(ValueError, match="already exists"):
        second._save()  # pylint: disable=protected-access


@pytest.mark.parametrize("arg", ["height", "width", "x_position", "y_position",
                                 "z_position", "tab_order", "background_color_alpha"])
@pytest.mark.parametrize("bad", ["10", 1.5, [1]])
def test_integer_arguments_are_checked(page, arg, bad):
    with pytest.raises(ValueError, match="must be an integer"):
        make(page, **{arg: bad})


def test_bool_is_not_a_size(page):
    with pytest.raises(ValueError):
        make(page, height=True)


def test_integer_error_names_the_argument(page):
    with pytest.raises(ValueError, match="height"):
        make(page, height=1.5)


@pytest.mark.parametrize("alpha", [-1, 101, 2.5, "5"])
def test_fill_alpha_out_of_range(page, alpha):
    with pytest.raises(ValueError, match="fill_color_alpha"):
        make(page, fill_color_alpha=alpha)


@pytest.mark.parametrize("alpha", [0, 100])
def test_fill_alpha_limits_accepted(page, alpha):
    visual = make(page, fill_color_alpha=alpha)
    fill = visual.visual_json["visual"]["objects"]["fill"][0]["properties"]
    assert fill["transparency"]["expr"]["Literal"]["Value"] == f"{alpha}D"


def test_default_json(page):
    data = make(page, alt_text="Alt").visual_json
    assert data["name"] == "v"
    assert data["$schema"].endswith("/visualContainer/1.3.0/schema.json")
    assert data["position"] == {"x": 10, "y": 20, "z": 6000, "height": 100, "width": 200,
                                "tabOrder": -1001}
    container = data["visual"]["visualContainerObjects"]
    assert container["general"][0]["properties"]["altText"]["expr"]["Literal"]["Value"] == "'Alt'"
    assert container["title"] == []
    assert container["background"][0]["properties"]["show"]["expr"]["Literal"]["Value"] == "false"
    assert data["visual"]["drillFilterOtherVisuals"] is True
    assert "parentGroupName" not in data


def test_title_and_font_size(page):
    title = make(page, visual_title="Hello", visual_title_font_size=14).visual_json[
        "visual"]["visualContainerObjects"]["title"][0]["properties"]
    assert title["text"]["expr"]["Literal"]["Value"] == "'Hello'"
    assert title["show"]["expr"]["Literal"]["Value"] == "true"
    assert title["fontSize"]["expr"]["Literal"]["Value"] == "14D"


def test_background_color_and_alpha(page):
    background = make(page, background_color="#ABCDEF", background_color_alpha=30).visual_json[
        "visual"]["visualContainerObjects"]["background"]
    assert background[1]["properties"]["show"]["expr"]["Literal"]["Value"] == "true"
    color = background[2]["properties"]
    assert color["color"]["solid"]["color"]["expr"]["Literal"]["Value"] == "'#ABCDEF'"
    assert color["transparency"]["expr"]["Literal"]["Value"] == "30D"


def test_fill_color(page):
    fill = make(page, fill_color="#FF0000").visual_json["visual"]["objects"]["fill"][0]["properties"]
    assert fill["fillColor"]["solid"]["color"]["expr"]["Literal"]["Value"] == "'#FF0000'"
    assert fill["transparency"]["expr"]["Literal"]["Value"] == "0D"


def test_no_fill_or_outline_by_default(page):
    objects = make(page).visual_json["visual"]["objects"]
    assert "fill" not in objects
    assert "outline" not in objects


def test_border(page):
    outline = make(page, border_color="#00FF00", border_width=4).visual_json[
        "visual"]["objects"]["outline"][0]["properties"]
    assert outline["lineColor"]["solid"]["color"]["expr"]["Literal"]["Value"] == "'#00FF00'"
    assert outline["weight"]["expr"]["Literal"]["Value"] == "4D"


def test_border_width_only_keeps_default_color(page):
    outline = make(page, border_width=2).visual_json["visual"]["objects"]["outline"][0]["properties"]
    assert outline["lineColor"]["solid"]["color"]["expr"]["Literal"]["Value"] == "'#2323ba'"


def test_parent_group(page):
    assert make(page, parent_group_id="group1").visual_json["parentGroupName"] == "group1"
