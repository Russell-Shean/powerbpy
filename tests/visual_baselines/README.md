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

## Current baselines

`page1.png`, `page2.png` and `page4.png` come from run
50330246051 (commit e8bce31, Power BI Desktop on `windows-latest`, 1920x1080).
`page3.png` is not approved yet: that run's page 3 screenshot has Desktop's
"Refresh … cyclic reference" dialog over the table. Approve page 3 from the
first run where it is clean (the workflow now opens the report with cached data
and never clicks Desktop's Refresh button).

`page5.png` was removed on 2027-01-02: page 5 was empty, and now holds the line
chart. Approve the new one from the first clean run of the `line-chart` work.
