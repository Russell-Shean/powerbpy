"""Unit tests for page background images (_BackgroundImage)."""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison

from pathlib import Path

import pytest

from conftest import read_json

IMAGE = "Taipei_skyline_at_sunset_20150607.jpg"


@pytest.mark.parametrize("alpha", [0, 101, 2.5, "50"])
def test_alpha_validation(page, examples_data, alpha):
    with pytest.raises(ValueError, match="alpha must be an integer"):
        page.add_background_image(str(examples_data / IMAGE), alpha=alpha)


@pytest.mark.parametrize("alpha", [1, 100])
def test_alpha_limits_accepted(page, examples_data, page_json, alpha):
    page.add_background_image(str(examples_data / IMAGE), alpha=alpha)
    image = page_json(page)["objects"]["background"][0]["properties"]
    assert image["transparency"]["expr"]["Literal"]["Value"] == f"{alpha}D"


def test_image_is_copied_and_registered(dashboard, page, examples_data):
    page.add_background_image(str(examples_data / IMAGE))
    assert (Path(dashboard.registered_resources_folder) / IMAGE).is_file()
    report = read_json(dashboard.report_json_path)
    package = next(p for p in report["resourcePackages"] if p["name"] == "RegisteredResources")
    assert {"name": IMAGE, "path": IMAGE, "type": "Image"} in package["items"]


def test_same_image_registered_once(dashboard, examples_data):
    for name in ("One", "Two"):
        dashboard.new_page(name).add_background_image(str(examples_data / IMAGE))
    report = read_json(dashboard.report_json_path)
    package = next(p for p in report["resourcePackages"] if p["name"] == "RegisteredResources")
    assert [i["name"] for i in package["items"]].count(IMAGE) == 1


def test_page_background_json(page, examples_data, page_json):
    page.add_background_image(str(examples_data / IMAGE), alpha=30, scaling_method="Fill")
    props = page_json(page)["objects"]["background"][0]["properties"]
    image = props["image"]["image"]
    assert image["name"]["expr"]["Literal"]["Value"] == f"'{IMAGE}'"
    assert image["url"]["expr"]["ResourcePackageItem"] == {
        "PackageName": "RegisteredResources", "PackageType": 1, "ItemName": IMAGE}
    assert image["scaling"]["expr"]["Literal"]["Value"] == "'Fill'"
    assert props["transparency"]["expr"]["Literal"]["Value"] == "30D"


def test_background_is_tracked(page, examples_data):
    background = page.add_background_image(str(examples_data / IMAGE))
    assert page.background_images == [background]
