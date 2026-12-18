# powerbpy tests

```bash
pip install -e ".[test]"
pytest                       # unit + integration (desktop/service tests are deselected)
pytest -m unit               # just the fast unit tests
pytest --cov=powerbpy --cov-branch --cov-report=term-missing
```

## Layout

| Path | What it holds |
|---|---|
| `unit/` | One file per powerbpy module, plus `test_pbi_checks.py` (tests for the checkers themselves) and `test_properties.py` (Hypothesis property tests). |
| `integration/test_scenario_checks.py` | Builds every dashboard in `scenarios.py` and runs every check in `pbi_checks.py` on it, one test per (scenario, check). |
| `integration/test_end_to_end.py` | Builds the full test dashboard (`src/test_script_prod.py`) and checks its pages, visuals and tables. |
| `integration/test_snapshots.py` | Compares generated files with the golden copies in `snapshots/`. |
| `desktop/` | Checks Power BI Desktop: screenshots against `visual_baselines/`, pages opened with cached data and no "incomplete or no data" banner, expected text on the canvas, and the DAX checks in `data_checks.dax`. Runs in the *Power BI Desktop screenshots* workflow. |
| `service/` | Checks PNGs exported from the Power BI service. Runs in the *Power BI service export* workflow. |
| `pbi_checks.py` | File checks: JSON schemas, TMDL syntax, model best practices (no summarized numeric columns, a format string on every measure), and cross-references (pages, fields, resources, navigation, bounds, model refs, diagram layout, literals). |
| `scenarios.py` | Small dashboards that each exercise one feature. Add a scenario here to cover a new feature. |
| `known_bugs.py` | Bugs the tests have found that are not fixed yet (see below). |
| `schemas/` | Cached Microsoft JSON schemas. Refresh with `python tests/schemas/download_schemas.py`. |

Tests are marked `unit`, `integration`, `desktop` or `service` automatically from their folder.

## Known bugs

Every bug found so far has been fixed (see `BUGS_FOUND_BY_TESTS.md`), so the
list is currently empty. When a new bug is found but not fixed yet, add it to
`known_bugs.py` and mark the tests that hit it `xfail(strict=True)`.
When the bug is fixed the test passes, strict mode reports that as a failure,
and you remove the marker (and the entry in `known_bugs.py`). Run
`pytest -rx` to list them.

## Snapshots

After an intended change to the generated files:

```bash
pytest tests/integration/test_snapshots.py --update-snapshots
git diff tests/snapshots      # review, then commit
```

UUIDs and the temporary folder path are replaced with `<UUID>` and `<ROOT>`.
The full-dashboard snapshot was recorded with pandas 3 and is skipped on pandas 2.

## Validators in CI

`.github/workflows/validate-report.yml` also runs Fab Inspector (report rules:
its base rules plus `.github/fab-inspector/powerbpy-rules.json`) and Tabular
Editor 2's Best Practice Analyzer (model rules, pinned copy in `.github/bpa/`) on the
generated test dashboard.
