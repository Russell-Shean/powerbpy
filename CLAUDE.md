# powerbpy

A Python package that writes Power BI dashboards as `.pbip` projects (PBIR report
JSON + TMDL semantic model). Source in `src/powerbpy/`; `Dashboard` (dashboard.py)
owns datasets and pages, `_Page` (page.py) owns visuals.

## Setup and checks

```bash
python -m venv .venv            # on Windows: py -3.14 -m venv .venv
.venv/Scripts/python -m pip install -e ".[test,lint,markdown,excel]"   # bin/ on Linux/macOS

pytest                          # unit + integration; desktop/service tests are deselected
ruff check .
pylint $(git ls-files '*.py')   # must score 10.00 (fail-under = 10)
```

Coverage must stay at or above 93% (`pytest --cov`). CI runs all three on Python
3.10-3.14, Ubuntu and Windows.

## How work is tracked

- `CLAUDE_PLAN.md`: the plan. Items are ticked when done, `[-]` marks options not
  taken, and results of experiments are written next to the item. Read it before
  starting; update it when you finish something.
- `BUGS_FOUND_BY_TESTS.md`: numbered bugs; issue numbers in the plan match.
- `tests/README.md`: test layout, snapshots, known-bugs workflow.

Finishing a fix (from the plan): remove its `xfail` / `tests/known_bugs.py` entry
(strict xfail fails the run if left), re-record snapshots with
`pytest tests/integration/test_snapshots.py --update-snapshots` and review
`git diff tests/snapshots`, then run pytest, ruff and pylint.

## CI workflows (.github/workflows)

- `tests.yml`: pytest matrix + Codecov; builds the test dashboard artifact.
- `pylint.yml`: ruff, pylint matrix, and a guard that `test_dashboard/` is never committed.
- `validate-report.yml`: Fab Inspector (report) and Tabular Editor BPA (model, rules pinned in `.github/bpa/`).
- `pbi-desktop-screenshots.yml` (experimental): installs Power BI Desktop on
  `windows-latest`, runs `Dashboard.refresh_with_desktop()`, then
  `.github/scripts/screenshot_pbip_pages.ps1` opens Desktop once, selects each
  page's tab (UI Automation), runs
  `tests/desktop/data_checks.dax`, saves screenshots and UI text, and
  `pytest tests/desktop -m desktop` checks them. Logs and screenshots are in the
  `dashboard-screenshots-<sha>` artifact (`gh run download <id>`). It runs on
  pushes that touch `src/`, the script, `tests/desktop/` or the baselines, and
  by hand: `gh workflow run pbi-desktop-screenshots.yml --ref <branch>`.
- `pbi-service-export.yml`: optional, needs Fabric secrets.

The test dashboard is built by `src/test_script_prod.py` (`build_test_dashboard()`),
into `test_dashboard/`, which is git-ignored.

## Power BI Desktop facts (learned by experiment; see CLAUDE_PLAN.md 31-33)

- A `.pbip` has no data. Desktop's data cache is
  `<name>.SemanticModel/.pbi/cache.abf`, written only by Desktop's Save. Without
  it Desktop shows "Some of the tables have incomplete or no data".
  `Dashboard.refresh_with_desktop()` creates it (TMSL refresh + Save on a temp
  copy, cache copied back). powerbpy deletes the cache whenever it changes the
  model (`Dashboard._invalidate_data_cache()`); call it from any new code that
  writes the semantic model.
- Desktop's local engine runs in Diskless mode: TMSL `backup`/`restore` are refused.
  TMSL `refresh` works (`Invoke-ASCmd`, SqlServer PowerShell module).
- Saving in Desktop rewrites the TMDL in its own style (unquoted names,
  compatibilityLevel 1606). Don't save the user's project with Desktop.
- Desktop's Home > Refresh button sometimes fails with a DateTable "cyclic
  reference" dialog; prefer the TMSL refresh in automation.
- UI Automation sees the report canvas (visual titles, table cells, legends). The
  "no data" banner itself is not visible to it, but Desktop's hidden screen-reader
  announcements of it are, and exist only if it was shown.
- Engine port files: MSI install under `%LOCALAPPDATA%\Microsoft\Power BI Desktop\AnalysisServicesWorkspaces`,
  Store install under `%USERPROFILE%\Microsoft\Power BI Desktop Store App\AnalysisServicesWorkspaces`.
  Store launcher: `%LOCALAPPDATA%\Microsoft\WindowsApps\PBIDesktopStore.exe`.
- UI automation fails while Windows is locked; run Desktop experiments on an
  unlocked session.
