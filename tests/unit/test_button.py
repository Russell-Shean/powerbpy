"""Unit tests for buttons (_Button via Page.add_button)."""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison

import pytest

import known_bugs

BASE = {"label": "My Button", "visual_id": "btn", "height": 40, "width": 120,
        "x_position": 10, "y_position": 20}


def literal(node):
    return node["expr"]["Literal"]["Value"]


def test_button_type_and_metadata(page, visual_json):
    data = visual_json(page.add_button(**BASE))
    assert data["visual"]["visualType"] == "actionButton"
    assert data["howCreated"] == "InsertVisualButton"


def test_button_is_tracked(page):
    button = page.add_button(**BASE)
    assert page.visuals == [button]


def test_label(page, visual_json):
    data = visual_json(page.add_button(**{**BASE, "label": "Download Data"}))
    text = data["visual"]["objects"]["text"][1]["properties"]
    assert literal(text["text"]) == "'Download Data'"
    assert literal(data["visual"]["objects"]["text"][0]["properties"]["show"]) == "true"


def test_default_background(page, visual_json):
    background = visual_json(page.add_button(**BASE))["visual"]["visualContainerObjects"]["background"]
    color = background[2]["properties"]
    assert literal(color["color"]["solid"]["color"]) == "'#3086C3'"
    assert literal(color["transparency"]) == "0D"


def test_custom_background(page, visual_json):
    data = visual_json(page.add_button(**BASE, background_color="#FFFF00", background_color_alpha=40))
    color = data["visual"]["visualContainerObjects"]["background"][2]["properties"]
    assert literal(color["color"]["solid"]["color"]) == "'#FFFF00'"
    assert literal(color["transparency"]) == "40D"


def test_no_link_by_default(page, visual_json):
    assert "visualLink" not in visual_json(page.add_button(**BASE))["visual"]["visualContainerObjects"]


def test_url_link(page, visual_json):
    data = visual_json(page.add_button(**BASE, url_link="https://example.com"))
    link = data["visual"]["visualContainerObjects"]["visualLink"][0]["properties"]
    assert literal(link["type"]) == "'WebUrl'"
    assert literal(link["webUrl"]) == "'https://example.com'"


def test_page_navigation_link(dashboard, visual_json):
    page = dashboard.new_page("One")
    dashboard.new_page("Two")
    data = visual_json(page.add_button(**BASE, page_navigation_link="page2"))
    link = data["visual"]["visualContainerObjects"]["visualLink"][0]["properties"]
    assert literal(link["type"]) == "'PageNavigation'"
    assert literal(link["navigationSection"]) == "'page2'"


def test_url_and_page_link_are_exclusive(page):
    with pytest.raises(ValueError, match="only supply a url_link OR"):
        page.add_button(**BASE, url_link="https://example.com", page_navigation_link="page1")


def test_link_to_missing_page_raises(page):
    with pytest.raises(ValueError, match="page you are trying to link"):
        page.add_button(**BASE, page_navigation_link="page9")


@known_bugs.xfail(known_bugs.ORPHAN_VISUAL_FOLDER)
def test_rejected_button_can_be_retried(page):
    with pytest.raises(ValueError):
        page.add_button(**BASE, page_navigation_link="page9")
    page.add_button(**BASE)


@known_bugs.xfail(known_bugs.LITERAL_QUOTES)
def test_apostrophe_in_label_is_escaped(page, visual_json):
    data = visual_json(page.add_button(**{**BASE, "label": "Don't"}))
    assert literal(data["visual"]["objects"]["text"][1]["properties"]["text"]) == "'Don''t'"
