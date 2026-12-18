"""Compare Power BI Desktop screenshots with approved baseline images.

These tests run in the "Power BI Desktop screenshots" workflow after the
screenshots are taken. Locally they are skipped unless ``SCREENSHOT_DIR`` is
set::

    SCREENSHOT_DIR=path/to/screenshots pytest -m desktop

Approving a new look: download the screenshots artifact from the workflow,
copy the page PNGs into ``tests/visual_baselines/`` and commit them.
"""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison

import os
from pathlib import Path

import pytest
from PIL import Image, ImageChops

BASELINE_DIR = Path(__file__).resolve().parents[1] / "visual_baselines"
SCREENSHOT_DIR = os.environ.get("SCREENSHOT_DIR")

# A pixel "differs" when any channel moves by more than this (0-255).
PIXEL_TOLERANCE = 32
# The page fails when more than this fraction of pixels differ.
MAX_DIFF_RATIO = float(os.environ.get("VISUAL_DIFF_MAX_RATIO", "0.01"))

pytestmark = pytest.mark.skipif(not SCREENSHOT_DIR, reason="SCREENSHOT_DIR is not set")


def screenshots():
    """Return the page screenshots to compare (failed captures excluded)."""
    if not SCREENSHOT_DIR:
        return []
    return sorted(p for p in Path(SCREENSHOT_DIR).glob("*.png") if "-FAILED" not in p.stem)


def diff_ratio(baseline, actual):
    """Return (fraction of differing pixels, diff mask image)."""
    baseline = baseline.convert("RGB")
    actual = actual.convert("RGB").resize(baseline.size)
    diff = ImageChops.difference(baseline, actual).convert("L")
    mask = diff.point(lambda value: 255 if value > PIXEL_TOLERANCE else 0)
    changed = sum(1 for value in mask.getdata() if value)
    return changed / (baseline.size[0] * baseline.size[1]), mask


def test_every_page_was_captured():
    """No page may have failed to render (the script saves *-FAILED.png)."""
    failed = sorted(p.name for p in Path(SCREENSHOT_DIR).glob("*-FAILED.png"))
    assert not failed, f"Power BI Desktop could not render: {failed}"
    assert screenshots(), "no screenshots were produced"


@pytest.mark.parametrize("shot", screenshots(), ids=lambda p: p.stem)
def test_page_matches_baseline(shot):
    """Each page must look like its approved baseline."""
    baseline_path = BASELINE_DIR / shot.name
    if not baseline_path.exists():
        pytest.skip(f"no baseline for {shot.name}; copy it into tests/visual_baselines to approve it")
    with Image.open(baseline_path) as baseline, Image.open(shot) as actual:
        ratio, mask = diff_ratio(baseline, actual)
    if ratio > MAX_DIFF_RATIO:
        diff_dir = Path(SCREENSHOT_DIR) / "diffs"
        diff_dir.mkdir(exist_ok=True)
        mask.save(diff_dir / shot.name)
    assert ratio <= MAX_DIFF_RATIO, (
        f"{shot.name}: {ratio:.2%} of pixels changed (limit {MAX_DIFF_RATIO:.2%}); "
        f"see diffs/{shot.name} in the screenshots artifact"
    )
