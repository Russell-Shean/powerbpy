# Visual baselines

Approved screenshots of each page of the test dashboard, as rendered by Power BI
Desktop in the **Power BI Desktop screenshots** workflow.

`tests/desktop/test_visual_regression.py` compares each new screenshot with the
file of the same name here (`page1.png`, `page2.png`, …). A page with no baseline
is skipped.

To approve a new look:

1. Open the workflow run and download the `dashboard-screenshots-<sha>` artifact.
2. Copy the page PNGs (not the `*-FAILED.png` files or the `diffs/` folder) here.
3. Commit them.

Desktop draws the ribbon and panes around the page, so a Desktop update can
change a screenshot without any change to powerbpy. Raise
`VISUAL_DIFF_MAX_RATIO` in the workflow, or refresh the baselines, when that
happens.
