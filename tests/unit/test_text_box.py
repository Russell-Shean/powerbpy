"""Unit tests for text boxes (_TextBox via Page.add_text_box)."""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison

BASE = {"visual_id": "tb", "height": 50, "width": 300, "x_position": 0, "y_position": 0}


def paragraph(data):
    return data["visual"]["objects"]["general"][0]["properties"]["paragraphs"][0]


def test_text_box_type(page, visual_json):
    data = visual_json(page.add_text_box(text="Hi", **BASE))
    assert data["visual"]["visualType"] == "textbox"


def test_defaults(page, visual_json):
    para = paragraph(visual_json(page.add_text_box(text="Hi", **BASE)))
    run = para["textRuns"][0]
    assert run["value"] == "Hi"
    assert run["textStyle"] == {"fontWeight": "bold", "fontSize": "32pt", "color": "#000000"}
    assert para["horizontalTextAlignment"] == "left"


def test_custom_font(page, visual_json):
    text_box = page.add_text_box(text="Hi", font_size=12, font_weight="normal",
                                 font_color="#FF0000", **BASE)
    style = paragraph(visual_json(text_box))["textRuns"][0]["textStyle"]
    assert style == {"fontWeight": "normal", "fontSize": "12pt", "color": "#FF0000"}


def test_text_is_stored_verbatim(page, visual_json):
    text = 'Quotes " and apostrophes \' and unicode ☕ and\nnew lines'
    assert paragraph(visual_json(page.add_text_box(text=text, **BASE)))["textRuns"][0]["value"] == text


def test_fill_and_background(page, visual_json):
    data = visual_json(page.add_text_box(text="Hi", fill_color="#00FF00", fill_color_alpha=10,
                                         background_color="#0000FF", **BASE))
    assert "fill" in data["visual"]["objects"]
    assert len(data["visual"]["visualContainerObjects"]["background"]) == 3


def test_text_box_is_tracked(page):
    text_box = page.add_text_box(text="Hi", **BASE)
    assert text_box in page.visuals
