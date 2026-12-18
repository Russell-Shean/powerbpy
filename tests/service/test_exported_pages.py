"""Check the pages exported from the Power BI service.

Run by the "Power BI service export" workflow after it deploys the test
dashboard and calls the Export To File API. Skipped unless
``PBI_EXPORT_DIR`` and ``PBI_PROJECT_DIR`` are set.
"""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison

import json
import os
from pathlib import Path

import pytest
from PIL import Image

EXPORT_DIR = os.environ.get("PBI_EXPORT_DIR")
PROJECT_DIR = os.environ.get("PBI_PROJECT_DIR")

pytestmark = pytest.mark.skipif(not (EXPORT_DIR and PROJECT_DIR),
                                reason="PBI_EXPORT_DIR / PBI_PROJECT_DIR not set")


def expected_pages():
    """Display names of the pages in the deployed project."""
    project = Path(PROJECT_DIR)
    pages_dir = project / f"{project.name}.Report" / "definition" / "pages"
    order = json.loads((pages_dir / "pages.json").read_text(encoding="utf-8"))["pageOrder"]
    return [json.loads((pages_dir / p / "page.json").read_text(encoding="utf-8"))["displayName"]
            for p in order]


def test_one_png_per_page():
    """The service exports one PNG for every page in pageOrder."""
    pngs = sorted(Path(EXPORT_DIR).glob("*.png"))
    assert len(pngs) == len(expected_pages()), [p.name for p in pngs]


def test_pngs_are_real_images():
    """Each exported PNG opens and is not blank."""
    for png in Path(EXPORT_DIR).glob("*.png"):
        with Image.open(png) as image:
            assert image.size[0] > 100 and image.size[1] > 100
            extrema = image.convert("L").getextrema()
            assert extrema[0] != extrema[1], f"{png.name} is a single flat colour"
