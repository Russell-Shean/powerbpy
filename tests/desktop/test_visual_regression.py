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


def dax_results():
    """Text of the DAX query results saved by the screenshot script."""
    path = Path(SCREENSHOT_DIR) / "dax-results.txt"
    if not path.exists():
        pytest.skip("dax-results.txt was not produced (no -DaxQueryFile?)")
    return path.read_text(encoding="utf-8-sig")


def test_accented_text_survives_import():
    """Store names with accents must not be garbled (bug 27: wrong CSV encoding).

    The report canvas is web content that UI Automation can't read, so this
    checks the model's data through a DAX query instead.
    """
    text = dax_results()
    assert "Franche-Comté" in text
    assert "ComtÃ" not in text


def test_no_dax_query_failed():
    """Every diagnostic DAX query in tests/desktop/data_checks.dax ran."""
    assert "ERROR:" not in dax_results()


def test_popups_were_closed():
    """Every pop-up listed in the workflow was closed before its screenshot."""
    logs = sorted(Path(SCREENSHOT_DIR).glob("*-popups.txt"))
    if not logs:
        pytest.skip("no pop-up logs were produced")
    still_open = [f"{log.name}: {line}" for log in logs
                  for line in log.read_text(encoding="utf-8-sig").splitlines()
                  if line.startswith("STILL OPEN")]
    assert not still_open, still_open


def test_no_incomplete_data_banner():
    """Desktop's own refresh ran, so its "incomplete or no data" banner isn't on screen (issue 32).

    The banner's text also exists, hidden, in every view's screen-reader text,
    so the screenshot script records only copies that are visible, as
    "VISIBLE BANNER at screenshot" in <page>-refresh.txt.
    """
    logs = sorted(Path(SCREENSHOT_DIR).glob("page*-refresh.txt"))
    if not logs:
        pytest.skip("no refresh logs were produced")
    showing = [log.name for log in logs
               if "VISIBLE BANNER at screenshot" in log.read_text(encoding="utf-8-sig")]
    assert not showing, f"the banner is on screen in {showing}"
