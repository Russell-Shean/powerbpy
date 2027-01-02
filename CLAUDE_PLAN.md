# Claude's plan

What Claude plans to do in this repo. Items are ticked as they are done. `[-]` marks an alternative option that was not chosen. Bug numbers match `BUGS_FOUND_BY_TESTS.md`.

**How every fix is finished:**

- Remove the matching `xfail` marker (or the `build_bug` / `xfail_checks` entry
  in `tests/scenarios.py`) and the entry in `tests/known_bugs.py`.
- The test then has to pass for real. Strict xfail fails the run if a fixed
  bug's marker is left in place.
- Re-record snapshots with `pytest tests/integration/test_snapshots.py --update-snapshots`
  when the generated files change, and review the diff before committing.
- Run `pytest`, `ruff check .` and `pylint $(git ls-files '*.py')`.

---

## Part 1: Proposed fixes for the bugs

### Critical

- [x] **1. pandas 3 drops text and date columns** (`data_set.py`, `_create_tmdl`)
- Stop comparing dtype names to strings. Choose the TMDL type with
  `pandas.api.types`:
  - `is_bool_dtype` → `dataType: boolean`, `summarizeBy: none`, M `type logical`
  - `is_integer_dtype` → `dataType: int64`, M `Int64.Type`
  - `is_float_dtype` → `dataType: double`, M `type number`
  - `is_datetime64_any_dtype` → `dataType: dateTime`, M `type date` (works for
    `datetime64[ns]`, `[us]`, `[ms]`)
  - `is_string_dtype` or `is_object_dtype` → `dataType: string`, M `type text`
- Give anything else a clear `ValueError` naming the column, instead of
  dropping it silently.
- Make the M `#"Replaced Value"` column list and the `#"Changed Type"` list use
  the same columns. Today they can differ.
- Replace `rename(..., inplace=True)` with assignment. It raises a Pandas4
  deprecation warning.
- Tests: the two `PANDAS3_TEXT_COLUMNS` xfails in `test_datasets.py` and the
  `field_references` scenario xfails start passing. Re-record the
  full-dashboard snapshot, which will now contain the text columns.

- [x] **2. Loading your own TMDL file fails and deletes the original** (`dataset_tmdl.py`)
- Use `shutil.copy` instead of `shutil.move`, and read the copy in the tables
  folder, not the old path.
- Take the table name from the file's `table <name>` line, not from the file
  name, so the two can't disagree.
- Make the lineage-tag regex tolerant of what follows the `lineageTag:` line
  (a measure, partition or annotation, not just `column`). Better still, read
  it with a small line parser.

- [x] **3. Default date table registered as `DataTable`** (`dataset_tmdl.py`)
- Set `self.dataset_name = "DateTable"`. With fix 2's "read the name from the
  file", this falls out automatically.

- [x] **4. Default date table fails on a new dashboard** (`dataset_tmdl.py`)
- `os.makedirs(self.dashboard.tables_folder, exist_ok=True)` before copying.
  `_DataSet` already does this for CSVs.

- [x] **5. Static-bin shape map with a legend crashes** (`shape_map.py` ~line 542, `page.py`)
- Change `text_box_id=` to `visual_id=`.
- Add `text_align` to `Page.add_text_box()` and pass it through. `_TextBox`
  already accepts it, but `Page.add_text_box` doesn't, so the call would still
  fail.
- Check in Desktop that the text-box legend looks right.

- [x] **6. The model's `.platform` is written to the report's `.platform`** (`dashboard.py` ~lines 182–193)
- Use `self.sm_platform_file_path` for the second read/write block.
- Fixes the `logical_ids` xfail in every scenario.

### Wrong output

- [x] **7. Chart aggregation is always Sum** (`chart.py`)
- Add a lookup table: `{"Sum": 0, "Avg": 1, "Average": 1, "Count": 2, "Min": 3, "Max": 4,
  "CountNonNull": 5, "Median": 6, "StandardDeviation": 7, "Variance": 8}`.
- Use it for `Function` in both the projection and the sort definition.
- Raise `ValueError` listing the allowed names for anything else.
- Document the allowed names in the docstring.

- [x] **8. `column_widths` ignored** (`table.py`)
- Append one entry per column straight to
  `self.visual_json["visual"]["objects"]["columnWidth"]`, with
  `properties.value` = `"<width>D"` and `selector.metadata` = `"<table>.<column>"`.
- Raise `ValueError` if a key isn't in `variables`.

- [x] **9. Apostrophes not escaped**
- Add one helper, e.g. `powerbpy/_quoting.py`:
  - `pbi_literal(text)` returns `"'" + str(text).replace("'", "''") + "'"`.
  - `tmdl_name(name)` always returns a quoted name with inner `'` doubled.
  - `dax_table(name)` returns `'name'` with the same escaping.
  - `m_string(text)` returns `"..."` with `"` doubled.
- Replace every hand-written `f"'{...}'"` literal in `visual.py`, `button.py`,
  `chart.py`, `card.py`, `slicer.py`, `table.py`, `shape.py`,
  `sankey_chart.py`, `shape_map.py` and `background_image.py` with
  `pbi_literal()`.
- Use `tmdl_name()` for column names in TMDL.

- [x] **10. CSV file name with a space gives invalid TMDL** (`data_set.py`, `dataset_csv.py`, `dataset_tmdl.py`, `shape_map.py`)
- Use `tmdl_name()` everywhere a table name is written: `table …`,
  `partition … = m`, `ref table …`.
- Use `dax_table()` inside DAX (`'my data'[col]`).
- Write the `PBI_QueryOrder` annotation with `json.dumps(list)`. Today it uses
  Python's `str(list)`, which only happens to look like JSON.
- Visual JSON keeps the plain name in `Entity`; JSON needs no quoting.

- [x] **11. Shape file registered again on every use** (`shape_map.py`, `background_image.py`)
- Move "copy into RegisteredResources and add to report.json unless already
  listed" into one helper, e.g. `Dashboard._register_resource(path, type)`.
- Call it from both places. `background_image.py` already has the
  duplicate check.

- [x] **12. `get_measures_list()` skips measures** (`dashboard.py`)
- Rewrite the parser:
  - A measure starts at a one-tab-indented `measure ` line.
  - It ends at the next one-tab-indented line or the end of the file.
  - Text between ``` fences belongs to the expression.
  - `///` comment lines just before a measure are its description.
- Return the DataFrame as well as printing or exporting it.
- Keep `starts_with` for backwards compatibility, but ignore it, and say so in
  the docstring.

### Validation and error handling

- [x] **13. A rejected visual can't be retried** (`visual.py` + every subclass)
- Split `_Visual.__init__` into two parts:
  - building the JSON in memory (no files touched);
  - a `_save()` method that checks the id is free, creates the folder and
    writes `visual.json`.
- Each subclass validates its arguments first and calls `self._save()` last,
  replacing its own `open(...)`/`json.dump`.
- Keep the "id already exists" check at the start of `__init__` too, so
  duplicates still fail fast.

- [x] **14. `load_page()` doesn't check the page exists** (`dashboard.py`, `page.py`)
- In `Dashboard.load_page`, raise `ValueError` if `page_id` isn't in
  `pages.json` `pageOrder` or its folder is missing.
- Move folder creation out of `_Page.__init__` into `new_page()`.

- [x] **15. `get_measures_list()` crashes with no tables**
- If `tables_folder` doesn't exist, print "Measures not found" and return an
  empty DataFrame.

- [x] **16. Markdown export needs `tabulate`**
- Option a: add `tabulate` to `dependencies`.
- Option b (proposed): keep it optional and, when it's missing, fall back to
  `df.to_string()` with a one-line hint. Add a `markdown` extra
  (`pip install powerbpy[markdown]`).
- `xlsx` export needs `openpyxl` in the same way, so give it the same
  treatment and an `excel` extra.

- [x] **17. `True`/`False` accepted as sizes**
- Use `isinstance(v, bool) or not isinstance(v, int)` in `_Visual`,
  `_BackgroundImage` and the alpha checks.

- [x] **18. The integer error shows the value, not the name**
- Loop over a dict `{"height": height, "width": width, ...}` and put the key in
  the message.
- Also fix the `fill_color_alpha` message, which says 1–100 but allows 0.

- [x] **19. Colours not validated**
- Add `validate_color(value, arg_name)` accepting `#RRGGBB` and `#RRGGBBAA`
  (the Sankey test uses 8 digits) and `None`.
- Call it for every colour argument, including the items of `color_palette`
  and `link_colors`.
- Raise `ValueError` with the argument name.

- [x] **20. Shape map error prints `{dataset_name}`**
- Add the missing `f` prefix (`shape_map.py` ~line 720).

### Azure blob CSV

- [x] **21. `warnings=True` crashes `add_blob_csv`** (`dataset_csv.py`)
- `import warnings as _warnings` at the top and call `_warnings.warn(...)`.
- Keep the public `warnings=` argument name so existing code keeps working.

- [x] **22. Blob paths turned into local paths** (`data_set.py`, `dataset_csv.py`)
- Give `_DataSet.__init__` a `local=True` flag.
- When `False`, keep `data_path` as given, with no `abspath` or `expanduser`.
- `_BlobCsv` passes `local=False`, and its M code uses the original blob path.

### Found by CI

- [x] **23. Can't create a dashboard on Python 3.10/3.11** (`dashboard.py` ~line 115)
- Replace `resources.as_file(traversable)` + `shutil.copytree` with a small
  recursive copy that walks `Traversable.iterdir()`, creating folders and
  writing `read_bytes()` for files.
- This works on 3.10+ and also when the package is installed as a zip.
- Python 3.12+ behaviour is unchanged. See Part 2-A for the other choices.

### From the validators

- [x] **24. Tabular Editor Best Practice Analyzer errors.** See Part 2-B.

- [x] **25. Tabular Editor Best Practice Analyzer warnings.** Leave them as warnings for now. *(Done: `DateTable.tmdl` now sorts `Month Name` by `Month` and `Year-Month` by `Year-Month Code`; the rest stay warnings.)*
- Optional: "Hide fact table columns" and "Month (as a string) must be sorted"
  could be fixed in `DateTable.tmdl` (`sortByColumn: 'Month'` on
  `Month Name` / `Year-Month`).
- The capitalisation rule depends on users' own table names, so leave that
  one alone.

- [x] **26. Fab Inspector "Ensure charts use theme colours" warnings.** *(Kept as warnings, as planned.)*
- These come from users choosing hex colours, so leave them as warnings.
- If they become noise, turn the rule off in a repo copy of the base rules
  (see 2-B option B for the same mechanism).

### Proposed order

| Step | Fixes | Why first |
|---|---|---|
| 1 | 23, 1, 6, 3, 4, 2 | Broken dashboards or crashes |
| 2 | 9, 10 | The shared quoting helper; touches many files, so do it in one PR |
| 3 | 13, 14 | Visual save order |
| 4 | 5, 7, 8, 11, 12, 15–22 | Everything else |
| 5 | 24 | Validator findings |

One PR per step makes review easier.

---

## Part 2: Implementation plans for the options

### 2-A. Python 3.10 / 3.11

- [x] **Option A (recommended): fix the template copy.** Implements bug 23 above.
- Keep the full Python 3.10–3.14 matrix in `tests.yml` and `pylint.yml`.
- pandas 3 needs Python 3.11+, so 3.10 keeps testing pandas 2. That's useful
  coverage.

- [-] **Option B: drop 3.10/3.11.** *(not chosen; option A was used instead)*
- `pyproject.toml`: `requires-python = ">=3.12"`.
- Remove 3.10 and 3.11 from both workflow matrices.
- Add a note to the README and release notes.
- Note: users on 3.10/3.11 would get an older powerbpy from PyPI rather than an
  error.

- [-] **Option C: allow them to fail for now.** *(not chosen; option A was used instead)*
- In `tests.yml`, add `continue-on-error: ${{ matrix.python-version == '3.10' || matrix.python-version == '3.11' }}`
  to the `pytest` job.
- Treat it as temporary, with a TODO pointing at this plan, because it hides
  real failures on those versions.

### 2-B. Tabular Editor Best Practice Analyzer findings

- [x] **Option A (recommended): fix the generated model.**
- `data_set.py`: write `summarizeBy: none` for numeric CSV columns.
  - powerbpy's charts set their own aggregation in the visual query, so charts
    keep working.
  - Check once in Desktop that dragging a column into a new visual by hand
    still behaves sensibly.
- `dashboard_resources/python_resources/DateTable.tmdl`: change every
  `summarizeBy: sum` to `summarizeBy: none`.
- `shape_map.py`: add a `formatString:` line to every generated measure:
  - `0` for the bin assignment;
  - `#,0.00` for `Measure Value` and the percentile measures;
  - `@` (text) for the `Bin N Range` and `Empty Bin` text measures.

  Check which format the rule accepts for text measures by re-running the job.
- `get_measures_list()` currently depends on `formatString:`, so do bug 12
  first or together with this.
- Add a Python check so this is caught before CI: a `pbi_checks` check, or a
  unit test, asserting numeric columns are `summarizeBy: none` and every
  measure has a `formatString`.

- [x] **Option B: keep a repo copy of the rules.** *(done as pinning only: the copy in .github/bpa/ is unchanged, because option A fixed the findings, so no rules were downgraded)*
- Commit `.github/bpa/BPARules.json`, copied from Microsoft's file.
- Set `"Severity": 2` (warning) for "Do not summarize numeric columns" and
  "Provide format string for measures".
- Point the workflow at the repo copy instead of downloading `master`. That
  also pins the rules, so a Microsoft change can't break CI unexpectedly.
- Record the source commit at the top of the file.

- [-] **Option C: report only, never fail.** *(not chosen; option A was used instead)*
- In `validate-report.yml`, keep printing the log and annotations but drop the
  `exit 1`.
- Or set `continue-on-error: true` on the `tabular-editor-bpa` job.
- Results stay visible as annotations and in the `tabular-editor-bpa-log`
  artifact.

Options A and B together are a reasonable end state: fix what powerbpy
controls, and pin the rules.

### 2-C. Power BI Desktop screenshot experiment

Diagnosis from run 50301203800:
- Desktop 2.161 installed and launched on `windows-2025`.
- The script asked for the model about 20 seconds after launch. Desktop's
  local engine was up, but the project hadn't loaded yet: one screenshot shows
  the splash screen, another an empty "Untitled" report.

- [x] **Option A (recommended): wait for the project to load.** In `screenshot_pbip_pages.ps1`:
1. After `Start-Process`, poll the UI Automation tree until a Desktop window
   title contains `test_dashboard` (the report name), with a timeout. Desktop
   shows `test_dashboard - Power BI Desktop` once the project is open.
2. Then poll the engine with
   `SELECT [CATALOG_NAME] FROM $SYSTEM.DBSCHEMA_CATALOGS` every 10 seconds until
   a database appears.
3. Then poll `SELECT [Name] FROM $SYSTEM.TMSCHEMA_TABLES` until the model's
   tables appear (the count should match the `.tmdl` files).
4. Only then refresh, wait for rendering, and take the screenshot.
5. Raise `LaunchTimeoutSeconds` to 600 for the first launch. Desktop's first
   start on a fresh runner is the slowest.

Also save the raw `Invoke-ASCmd` response to `<page>-engine.txt` when parsing
fails, so the next failure is easier to read.

- [x] **Option B: A plus retries and more logging.**
- Wrap each page in up to two attempts. On failure, kill Desktop, wait, and
  launch again.
- Save the UI text, a screenshot and the engine response for every attempt
  (`page1-attempt1.png`, …).
- Stop Desktop with a polite close first (`CloseMainWindow()`, wait 15 s),
  then `Stop-Process`. Its trace logs were empty this time, probably because it
  was force-killed.

- [-] **Option C: leave it as is.** *(not chosen; options A and B were used)*
- No changes. The run already shows Desktop can be installed and launched on
  GitHub's runners; whether it can open the project is unknown.

- [-] **Option D: run it only when asked.** *(not chosen; it still runs on every push)*
- In `pbi-desktop-screenshots.yml`, change `on:` to `workflow_dispatch:` (and
  optionally `pull_request` with a `desktop` label filter) so it doesn't turn
  every push red while it's being tuned.
- Switch back to `push` once it passes reliably.

Then, once screenshots work:
- Download the first good screenshots artifact, look at each page, and commit
  the good ones to `tests/visual_baselines/` so the comparison test has
  something to compare against.

### 2-D. Validator error check

- [x] **Option A (recommended): look for both formats.**
- In `validate-report.yml`'s Fab Inspector step, change
  `grep -q '^::error'` to `grep -qE '^(::error|##\[error\])'`.
- Keep the exit-code check too.
- Tabular Editor already fails through its exit code, which is reliable (see
  its `ErrorCount` logic), so it needs no change.

- [-] **Option B: rely only on exit codes.** *(not chosen; option A was used instead)*
- Drop the grep and fail only when `fab-inspector` exits non-zero.
- First confirm Fab Inspector exits non-zero on an error-level rule failure,
  e.g. by temporarily adding a rule that always fails in a test branch. The
  docs don't say, and option A doesn't depend on it.

---

## Also planned (housekeeping)

- [x] Commit `BUGS_FOUND_BY_TESTS.md` and this file.
- [x] *(Resolved in Part 4: removed and git-ignored.)* **Needed your decision:** whether to keep the committed `test_dashboard/` sample. CI no longer
  uses it, and it was built with pandas 2 and the old code. It also contains a
  path from your machine (`C:\Users\rshea\...`), so rebuilding it on Linux would
  break it for Windows; rebuild it on your machine or delete it.
- [x] `CLAUDE.md` filled in (setup, test and lint commands, the known-bugs
  workflow, where plans live, Power BI Desktop facts learned the hard way).

---

## Part 3: Follow-ups found after CI went green (commit 618ea60)

Every workflow passed on 618ea60, including **Power BI Desktop screenshots**:
all five pages opened, refreshed and rendered on the first attempt. Looking
at the screenshots (artifact `dashboard-screenshots-618ea60…`, run
50307998304) shows three problems no test catches yet. None of these are
started.

- [x] **27. Accented characters are garbled.** *(Done. `Csv.Document` now uses `Encoding=65001` (UTF-8), and `add_local_csv(..., encoding="utf-8")` accepts e.g. `"cp1252"` for older Windows files, reading with pandas and telling Power BI the matching code page. The blob CSV M code also uses 65001. Unit tests cover UTF-8, cp1252 and unknown encodings. A Desktop test checks "Franche-Comté" through a DAX query, because UI Automation can't read the report canvas (see 31).)*
  Original report: "Franche-Comté" shows as
  "Franche-ComtÃ©". `dataset_csv.py` writes `Csv.Document(..., Encoding=1252, ...)`,
  but the CSVs are UTF-8.
  - Proposed fix: write `Encoding=65001` (UTF-8), or detect the file's encoding
    and allow an `encoding=` argument on `add_local_csv`.
  - Test: a unit test asserting the partition's `Encoding=` matches the file;
    a scenario with non-ASCII values; a check of the Desktop screenshot text
    (`page3-ui.txt` lists the table cells).
- [x] **28. The shape map isn't coloured until a season is clicked.** *(Option A done: `_Slicer` no longer writes the placeholder filter, so slicers open with nothing selected, and `add_slicer(..., default_value=...)` can preselect a real, escaped value. Unit tests cover no filter, `default_value`, escaping and the map's slicer. Confirmed in CI run 50315488345: the map opens coloured. Its DAX results: no filter gives Measure Value 601; season \"Fall\" gives 167 with Bin 1 Range \"1-1.4\" (the map's legend); the old placeholder value gives a blank Measure Value and Bin 1 Range \"-0.01\" (the old grey-map legend). Because the slicer is single-select, Power BI selects its first value (\"Fall\") on open, so the map opens on one season, which keeps the bins consistent. Option C is no longer needed.)*

  *(Option B done: `_percentile_dax()` in `shape_map.py` writes every percentile as `CALCULATE ( PERCENTILEX.INC ( VALUES ( location ), [Measure Value], p ), REMOVEFILTERS ( location ), <filter> )`, used by the Bin Assignment, Bin N Range and N percentile measures. Checked in Power BI Desktop 2.161 on the test dashboard: with no season selected, the 100th percentile is 76, the largest county total (Pierce), and the top bin is "25.01-76" (before, the bins came from single county-season rows and topped out far below the coloured values); with Fall selected the bins are unchanged ("1-1.4" … "8.61-27"), so the page 2 baseline still applies; no county with data falls in the grey 0 bin. Desktop test: `test_map_bins_match_coloured_values` (DAX checks in `tests/desktop/data_checks.dax`).)*

  **Why it happens.**
  - `_Slicer` (`src/powerbpy/slicer.py`) always saves a filter in
    `objects.general[0].properties.filter`. It is an `In` condition selecting a
    single value: `'Click on any other button to get rid of this extra button'`.
  - That value doesn't exist in the column, so when the report opens, the
    slicer filters `wa_bigfoot_by_county` to **zero rows**. It shows up as the
    dark extra box under the seasons.
  - With no rows, `[Measure Value]` is blank, so `[Bin Assignment Measure]`
    takes its `ISBLANK(...) → 0` branch. The map's conditional colour for 0 is
    grey `#808080` (`shape_map.py` ~line 438), so every county is grey.
  - The percentile measures are blank too, so each bin's bounds become
    `blank` and `blank + 0.01` steps. That is exactly the legend in the
    screenshot: `-0.01`, `0.02-0.03`, `0.04-0.05`, …
  - Clicking a real season replaces the placeholder filter, so the rows come
    back and the map colours normally.
  - This affects **every** slicer made with `add_slicer`, not only the map's:
    each one opens with everything it filters empty.
  - The next Desktop run's `dax-results.txt` will confirm it. The queries in
    `tests/desktop/data_checks.dax` compare the measures with no filter,
    filtered to "Fall", and filtered to the placeholder value.

  **Proposed source changes:**
  - **A (recommended): drop the placeholder filter.**
    - Remove the `"filter"` block from `_Slicer`'s `general` properties, so
      slicers open with nothing selected (all data visible).
    - Keep `strictSingleSelect`.
    - Add an optional `default_value=None` argument to `Page.add_slicer`. When
      given, write the same `In` filter with that real value (escaped with
      `pbi_literal`), so a slicer can open on a chosen value.
  - **B: make the percentiles correct when no season is selected.** With A
    alone and nothing selected:
    - the percentiles are taken over individual county-season rows
      (`PERCENTILE.INC(table[count], p)`);
    - but `[Measure Value]` sums all seasons for a county;
    - so the bins and the coloured values disagree.

    Compute the percentiles over the per-county values instead:
    `PERCENTILEX.INC(ALL(table[location]), [Measure Value], p)`, wrapped in
    the existing filter context. Make that change in `_add_bin_measures` and
    `_generate_bin_ranges`. The map is then right for "all seasons" and for
    any single season.
  - **C: preselect a real season for the map.** `add_shape_map` passes
    `default_value=<first value of filtering_var>` to `add_slicer`. This needs
    the column's values, which are available from the dataset's DataFrame
    (`dashboard.datasets`) for CSV tables. It's a smaller change than B, but
    the map then always opens on one season.
  - **Tests:**
    - a unit test that a new slicer has no filter (or exactly the `default_value`);
    - a `pbi_checks` check that any slicer filter value exists in the column
      (for CSV-backed tables);
    - a Desktop DAX check that `[Bin Assignment Measure]` is non-blank for at
      least one county with no filter applied.

- [x] **29. Desktop pop-ups cover the screenshots.** *(Done, waiting on a CI run to confirm. The workflow passes `-PopupTitles` to the script. Before each screenshot it finds each title with UI Automation and the pop-up's own Close/Dismiss button (a sibling, or inside a parent narrower than 80% of the window, so the title bar's Close is never used). It invokes the button, or clicks its centre as a fallback, retries for 3 rounds, and logs to `<page>-popups.txt`. `test_popups_were_closed` fails if any pop-up is still open.)*
  Original report: "Optimize your report for
  mobile" and "Collaborate and share" sit over the report.
  - Proposed fix: in `screenshot_pbip_pages.ps1`, find those windows/panes with
    UI Automation and invoke their close (✕) buttons before taking the
    screenshot.
  - If any pop-up is a first-run setting, turn it off first in Desktop's
    `%LOCALAPPDATA%\Microsoft\Power BI Desktop\User.zip` options, or with a
    registry policy, before launch.
- [x] **31. UI Automation can't see the report canvas.** *(Resolved: the premise was wrong. Desktop's UI Automation tree does include the report canvas, with no flag: CI run 50330246051's `page3-ui.txt` lists "Contoso Store Alaska" and "Franche-Comté", `page1-ui.txt` the chart title, and a local Desktop 2.161 dump showed visual titles, axis labels and `visualContainer` groups. `--force-renderer-accessibility` changed nothing (same 743 elements). The canvas only looked unreadable earlier because the visuals were empty before the data loaded. What was really missing: the error scan didn't know Desktop's refresh dialog ("3 queries are blocked by the following error … A cyclic reference was encountered"), which sat over the page 3 screenshot while CI passed. Added "queries are blocked" and "cyclic reference" to the scan, and `test_canvas_shows_expected_text` checks known text on pages 1-4. The original proposal is kept below.)*
  Desktop's report is embedded WebView2 web content (`reportView.html`). The
  UI text dump stops at its root, so the "Can't display the visual" scan never
  sees what is drawn on the page.

  **Proposed solution, in order of effort:**
  1. **Turn on the web content's accessibility tree** (one line, try first).
     - Before `Start-Process`, set
       `$env:WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS = "--force-renderer-accessibility"`.
     - Chromium then exposes the DOM to UI Automation, so the existing
       `Get-PowerBIUiText` scan should start seeing visual titles, table cells
       and error placeholders.
     - Verify: look for a table cell (e.g. "Contoso Store Alaska") in
       `page3-ui.txt`. If it appears, add a Desktop test for it and keep the
       error-pattern scan as is.
  2. **If that isn't enough, read the DOM over the DevTools protocol.**
     - Launch Desktop with
       `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9222`.
     - From Python (Playwright's `chromium.connect_over_cdp("http://localhost:9222")`),
       find the `reportView.html` target and query it:
       - `visual-container` elements, one per visual;
       - their error placeholders (`.visualError`, "Can't display the visual");
       - and the text of each visual.
     - Write the results to `<page>-visuals.json` for a Desktop test to check.
       This is what `pbidriver` does.
     - It needs Playwright on the runner (`pip install playwright`; no browser
       download, because it attaches to Desktop's WebView2).
  3. Either way, keep the DAX checks. They test the data independently of how
     it is drawn.
- [x] **32. Desktop warns "Some of the tables have incomplete or no data."** *(Done: `Dashboard.refresh_with_desktop()` and the message after `Dashboard.create()`; see "Piece 2 results" below.)*

  **Why it happens.**
  - A PBIP project keeps only the model's *definition* (TMDL). The data cache,
    `<name>.SemanticModel/.pbi/cache.abf`, is written by Desktop when the
    project is saved after a refresh, and powerbpy never creates it.
    (`.pbi/cache.abf` is also git-ignored by Desktop's own `.gitignore`.)
  - So on first open every table is empty, and Desktop shows the banner
    until its own Refresh runs.
  - The CI script used to refresh by sending TMSL straight to Desktop's engine.
    That loads the data (the visuals draw), but Desktop's UI doesn't know a
    refresh happened, so the banner stays.
  - Clicking Refresh in Desktop runs the refresh through Desktop itself and
    clears it, which matches what you saw.

  **Piece 1, testing (done; first attempt fixed, waiting on CI).**
  - First CI run (50315488345): the script found and clicked a `Refresh`
    element, but it was the split button's drop-down half. It opened the
    "Schema and data / Schema / Data" menu, so no refresh ran and the banner
    stayed (the check caught it). The script now picks "Schema and data"
    (or the "Data" menu item) when that menu opens.
  - `screenshot_pbip_pages.ps1` now clicks Desktop's own **Home > Refresh**
    button (UI Automation).
  - It waits until the refresh dialog has closed and the banner is gone, and
    logs to `<page>-refresh.txt`.
  - It falls back to the TMSL refresh only if the button can't be used.
  - `test_no_incomplete_data_banner` fails if any page's UI text still shows
    the banner. Screenshots and baselines are then taken from a fully
    refreshed report.

  **Piece 2, end users: open already refreshed (proposal).** Only Power BI's
  engine can write `cache.abf`, so the data has to be loaded once by Power BI
  Desktop, then saved. Options:
  - **A (recommended): `Dashboard.refresh_with_desktop()` / `powerbpy refresh <folder>`.**
    - A Windows-only helper that reuses the CI script's steps:
      1. open the `.pbip` in Power BI Desktop;
      2. wait for the model;
      3. click Refresh and wait for it to finish;
      4. save (`Ctrl+S` through UI Automation, or the Save button);
      5. close.
    - Desktop then writes `.pbi/cache.abf`, and the next open shows the data
      with no banner.
    - Ship the PowerShell logic inside the package (as package data) and call
      it with `subprocess` from Python. Raise a clear error on non-Windows or
      when Desktop isn't installed.
    - Document that `cache.abf` should stay out of git, which Desktop's
      `.gitignore` already handles.
  - **B: produce a `.pbix` instead.** The same automation, but "Save as" a
    `.pbix`, which always contains the data.
    - Useful for sharing a finished report.
    - Harder to automate, because it goes through a file dialog.
  - **C: tell users.** Until A exists, add a line to the docs and to the
    message printed after `Dashboard.create()`: *"Open the .pbip and click
    Home > Refresh once, then save; the data will be cached from then on."*
    No code risk; do it now regardless.
  - (Not possible: there is no PBIP/TMDL setting that makes Desktop refresh
    on open.)

  **Piece 2 results (experiments on Desktop 2.161, Store version, 2026-12-19).**
  - Research: Microsoft's PBIP docs confirm a project without `cache.abf` opens
    "without data"; no refresh-on-open setting exists; ABF is an undocumented
    Analysis Services backup format no library writes.
  - **Option C failed.** A TMSL `backup` sent to Desktop's engine is refused:
    "The following admin operations are not supported when server is running in
    Diskless mode: Backup/Restore …". The TMSL `refresh` itself loaded all four
    tables in about 4 s.
  - **Built on B, with the TMSL refresh** (the fallback chosen if C failed):
    TMSL refresh, then Desktop's own Save button. Desktop wrote `cache.abf`
    (182 KB); reopening showed data at once, no banner. CI run 50330246051 had
    shown Desktop's Refresh *button* failing on 2 of 5 pages (the cyclic
    reference dialog, 5-minute timeouts), so the button isn't used.
  - Saving rewrites every definition file in Desktop's style (unquoted names,
    `compatibilityLevel` 1567 → 1606, reordered refs). So the refresh runs on a
    temporary copy and only `cache.abf` is copied back; a transplanted cache
    opened fine with powerbpy's untouched files.
  - Code: `Dashboard.refresh_with_desktop()` (Windows; needs Desktop and the
    SqlServer PowerShell module) runs the packaged
    `src/powerbpy/desktop_resources/refresh_and_save.ps1`. It finds its own
    Desktop instance by process id and closes only that one. End to end on the
    test dashboard: 40 s.
  - `Dashboard._invalidate_data_cache()` deletes a stale cache whenever powerbpy
    changes the model (`_register_table` for every dataset, and shape map
    measures), so the ossie-converters #337 failure can't happen.
  - Option A (tell users): printed by `Dashboard.create()`, and in the README
    and `docs/basic_setup.qmd`.
  - The old banner check could never fail: every copy of the banner text in the
    UI Automation tree is a hidden screen-reader announcement
    (`cdk-live-announcer`), reported offscreen even while the banner is on
    screen. Those announcements exist only if the banner was shown (3 copies
    when opened without data, 0 with the cache), so CI now fails on any
    ("BANNER ANNOUNCED").
  - CI now calls `refresh_with_desktop()` before the screenshots, and every page
    must open with cached data (`test_pages_open_with_cached_data`); the script
    falls back to a TMSL refresh only to still get screenshots.
- [ ] **33. Desktop's Refresh button: "A cyclic reference was encountered during
  evaluation" (DateTable).** Seen on 2 of 5 pages in CI run 50330246051, and not
  on the other 3; the TMSL refresh never hit it. The DateTable M code has no
  self-reference. Hypothesis: clicking Refresh while Desktop is still evaluating
  queries after opening the project. Users who click Refresh later may never see
  it; CI no longer clicks the button. Reproduce locally before changing anything.
  *(2026-12-19: not reproduced locally. 7 clicks on a cacheless project, each made
  0 s after the model loaded (3 with Desktop on all 6 cores, 4 pinned to 1 core
  to imitate the 2-4 core runner): all loaded data with no dialog. In CI it hit
  pages 1 and 3 of the same run, not 2, 4 or 5. Web reports describe the same
  thing: the error comes and goes on a first refresh, hits a different table
  each time, and a second refresh works. Their workaround is turning off
  "parallel loading of tables" (`parallelQueryLoading` in
  `.pbi/editorSettings.json`). So far it looks like a Desktop mashup-engine race
  and not a bug in powerbpy's M. Next, only if users report it: in CI, set
  `parallelQueryLoading: false` on a copy and click Refresh on every page, to see
  whether it stops. Low priority: refresh_with_desktop() uses TMSL, which has
  never hit it.)*
- [x] **34. Make the Desktop workflow faster (it took 29-37 minutes).**
  Timings: install Desktop ~5.5 min (the installer, not the download, so
  caching it doesn't help); screenshots 14-22 min because Desktop was
  relaunched for every page (60 s fixed render wait + ~25 s shutdown, plus
  failed-refresh timeouts); refresh_with_desktop() hit its 900 s timeout once.
  - [x] Option 1: one Desktop session; select each page's tab through UI
    Automation (TabItem, SelectionItemPattern); wait for the page's ready text
    and for the UI text to settle instead of 60 s; Escape closes the tab's
    focus tooltip. Locally: all 5 pages in 100 s.
  - [x] Option 2: refresh_with_desktop() timeout 900 -> 300 s in CI; on failure
    it saves a screenshot and UI text (POWERBPY_DIAGNOSTICS_DIR). Those showed
    why it failed in CI: "Unable to save document. The project content path is
    outside the Project directory". The runner's TEMP is an 8.3 short path
    (C:\Users\RUNNER~1); Desktop expands it and refuses to save. Fixed with
    os.path.realpath on the temp folder.
  - Run 50382474889 (fb54181): screenshot step 3.3 min (was 14-22); all
    baseline comparisons passed; whole run 16 min, of which 5.4 min was the
    failed cache step.
  - [x] Option 3: run on pushes that touch src/, pyproject.toml, the script,
    the workflow, tests/desktop or the baselines, and by hand.
  - [-] Cache the installer (download is 10 s); self-hosted runner (unsafe on a
    public repo); matrix per page (5x the minutes). Larger runner with a custom
    image: paid; revisit if ~10 min is still too long.
- [x] **30. Approve the first visual baselines.** *(Pages 1, 2, 4 and 5 approved from run 50330246051 (commit e8bce31). Page 3 is not: Desktop's cyclic reference dialog (issue 33) covers its table. Approve page 3 from the first clean run.)* After 29 is fixed, copy the
  page PNGs from a passing run into `tests/visual_baselines/`, so the
  regression test compares instead of skipping.


---

## Part 5: Code review follow-ups (2026-12-19)

- [ ] **35. Sankey node order can't be set.** `add_sankey_chart()`'s
  `starting_var_values` / `ending_var_values` only choose link colours (one
  `links` entry per pair). Page 3 draws the left nodes as Medium, Large, Small
  although `["Large", "Medium", "Small"]` was passed. Why, from the visual's
  source (github.com/microsoft/powerbi-visuals-sankey, `src/sankeyDiagram.ts`,
  `capabilities.json`):
  - No object or property sets node order. Its data is sorted implicitly by
    Weight, and nodes are stacked in each column in the order the visual builds
    them.
  - `sortColumns()` (by name or weight) exists in the source but is not called.
  - The only control is `nodeComplexSettings.nodePositions`: a JSON string,
    `[{"name", "x", "y", "columnIndex"}]` in pixels, plus `viewportSize`, which
    the visual saves when someone drags a node. It is used only when it lists
    every node by its exact internal name (nodes on both sides with the same
    value get a `_SK_SELFLINK` suffix); otherwise the visual resets it.
  Options, none tried yet:
  - (a) Write `nodePositions` from Python. Node heights depend on the data, so
    positions would have to be computed from row counts read at build time, and
    they go stale when the data changes.
  - (b) Add a `sortDefinition` on Source/Destination and check in Desktop
    whether the visual keeps that order (alphabetical only, unless a sort-by
    column is added).
  - (c) Document it as a limitation (done in the docstring).
- [x] **36. Sankey JSON bugs (found in review, fixed).** `cyclesLinks` was
  assigned twice: the second assignment dropped `drawCycles` and
  `selfLinksWeight` and put `nodesWidth` there, but `nodesWidth` belongs to
  `nodes`. Default link colours were grouped by the wrong side whenever the two
  value lists had different lengths. Rendering is unchanged: the values are the
  visual's defaults (Duplicate, false, 10).
- [x] **37. Shared JSON builders.** `src/powerbpy/_pbi_json.py` (literal,
  solid/theme colour, column/measure/aggregation, projection, comparison,
  object_entry) plus `_Visual.set_object()` and `set_query()`. Every visual
  uses them. Checked by building all 31 scenarios before and after the
  refactor: the parsed JSON is identical except for the Sankey fixes in 36.
- [x] **38. Naming and clean-up.**
  - Renamed sanky to Sankey everywhere: module, class, `add_sankey_chart()`,
    the docs page folder and images. `add_sanky_chart()` stays as a deprecated
    alias.
  - `add_chart` / `add_sankey_chart` take `visual_title`
    (+ `visual_title_font_size`). `chart_title` / `chart_title_font_size` still
    work, with a DeprecationWarning. `table_title` and `map_title` are not
    renamed yet.
  - `tab_order` is documented from Microsoft's schema description and Desktop's
    Selection pane.
  - Removed the debug prints in `_Visual` and the "SAS url" print, and the
    commented-out type checks and arguments.
  - Template provenance: `PBIDesktopVersion = 2.137.952.0 (24.10)` matches when
    it was made (October 2024 build, CY24SU10 theme, first committed
    2025-02-07), so it was kept; recorded in CLAUDE.md.
- [ ] **39. One visualContainer schema version (decision needed).** Visuals
  write 1.3.0 (most), 2.3.0 (table, Sankey) or 2.4.0 (shape). In an experiment,
  every visual from the 31 scenarios validates against 2.4.0 unchanged.
  Microsoft's changelogs show 1.3.0 to 2.4.0 as additive (new formatting
  options; 2.0.0 only changed advanced slicer IDs, which powerbpy doesn't use).
  The cost is the minimum Desktop version: Desktop builds older than a file's
  schema refuse it ("Can't resolve schema"). Today a dashboard with only text
  boxes and charts opens in October 2024 Desktop; 2.4.0 needs November 2025 or
  later. Desktop 2.159+ writes 2.14.0, which Microsoft hasn't published, so
  validators can't fetch it. Proposal: 2.4.0 everywhere, kept as one constant
  in `_Visual`, with the vendored test schemas updated to match.
- [ ] **40. Dashboard.load() reads nothing from disk. On hold (2027-01-01: leave
  it as it is for now).**
  Findings:
  - `Dashboard.load(path)` only checks that the `.Report` folder, the
    `.SemanticModel` folder and the `.pbip` file exist. `pages`, `datasets`
    and every page's `visuals` stay empty.
  - `load_page(page_id)` returns a `_Page` you can add visuals to, but it
    knows nothing about the visuals already on the page.
  - So a loaded dashboard can be added to, but not inspected or changed: there
    is no way to list its visuals, move one, change a title or remove one.
    `list_pages()` reads `pages.json`, but `dashboard.pages` doesn't reflect it.
  - Visuals made in Power BI Desktop contain properties powerbpy doesn't model,
    so whatever reads them must keep unknown JSON intact.
  - The new JSON layer (`_pbi_json`, `_Visual.set_object()`, item 37) already
    gives a way to edit a visual's JSON once it is loaded.

  | Option | How it works | Pros | Cons |
  |---|---|---|---|
  | A. Page index | `load()` reads `pages.json` and each `page.json` and fills `dashboard.pages`; each page lists its visuals by id and type | Small; makes `load_page()`, `list_pages()` and `pages` consistent | Still can't change an existing visual |
  | B. Full object model | Each visual class gets `from_json()` that rebuilds it (title, position, colours, fields), plus `update_*` / `remove_*` methods | Real editing with typed arguments; needed for a dashboard-to-code exporter | Large; every visual must parse back what it writes; Desktop-made visuals have things powerbpy doesn't model |
  | C. Raw JSON wrapper | Every loaded visual becomes a generic object that holds its JSON and offers `set_object()`, `position`, `remove()`, `save()` | Works for any visual, including Desktop-made ones; reuses the JSON layer | Users deal with raw Power BI property names |
  | D. A, then C, then B per visual | Page index first; wrap visuals raw; add typed parsing to the most-used visuals over time | Delivers value early; matches the JSON layer | Two ways to touch a visual for a while |

  Recommendation when this is picked up: D.
- [ ] **41. Generated docs in the repo.** *(2027-01-01: option 1 done: `docs/docs/` is no longer tracked. The workflow publishes only from `main` and releases; pull requests and `dev-*` branches still build the site, without publishing. Staging options are in item 42. The remaining generated files are still committed.)* `docs/docs/` (36
  files) is an old local render output: already in `.gitignore`, but committed
  before that. The site is built in CI (quartodoc, then `quarto publish
  gh-pages`) and served from the `gh-pages` branch. `docs/reference/*.qmd`,
  `docs/_sidebar.yml`, `docs/objects.json` and `docs/index.qmd` are also
  generated in CI but committed. The workflow also publishes from pull
  requests and `dev-*` branches.

- [ ] **42. A staging copy of the docs site.** *(2027-01-01: option 3 chosen, with Cloudflare Pages. The workflow deploys PR builds to `pr-N.powerbpy-docs.pages.dev` and `dev-*` branches to `<branch>.powerbpy-docs.pages.dev`, and comments the link on the PR. Waiting for the `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` repository secrets; until they exist the preview steps are skipped. No Cloudflare token was found in this repo, its environments, the user's other repos, or on this machine.)* Goal: see how a
  pull request or `dev-*` push renders without touching the live site.
  | Option | How | Pros | Cons |
  |---|---|---|---|
  | 1. PR previews in a `gh-pages` subfolder | `rossjrw/pr-preview-action` puts each PR's build at `…/powerbpy/pr-preview/pr-N/`, comments the link on the PR, removes it when the PR closes | Reuses the existing gh-pages setup and domain; automatic | Previews are public on the live domain (add `noindex`); PRs from forks can't write to gh-pages; needs care not to clash with `quarto publish` |
  | 2. Separate staging repository | Publish dev/PR builds with `quarto publish gh-pages` into e.g. `powerbpy-docs-staging` (its own Pages site) | Live site completely untouched; one stable staging URL | A second repo plus a token or deploy key; one shared staging site (last build wins) |
  | 3. Netlify (or Cloudflare Pages) deploy previews | `quarto publish netlify` or the host's GitHub app builds each PR at its own URL | A URL per PR and per branch, removed automatically; free tier | A third-party account and token secret |
  | 4. Download the built site as an artifact | Upload `docs/docs` with `actions/upload-artifact`; open it locally (`python -m http.server`) | No hosting or secrets; private | Manual: download and unzip each time |
  | 5. Local preview only | `quarto preview docs` on your machine | Nothing to set up in CI | Doesn't check the CI build itself |
  Not possible: GitHub Pages serves one site per repository, so a second
  "environment" in the same repo can't host previews.
- [ ] **44. powerbpy makes every numeric column "Don't summarize".**
  `add_local_csv()` writes `summarizeBy: none` and the annotation
  `SummarizationSetBy = User` for numeric columns. Desktop's own default for a
  numeric CSV column is `summarizeBy: sum`. Found while recording the line
  chart: adding Sales First 180 Days to a chart put it in the Legend well as a
  plain column instead of summing it in Y. powerbpy's own visuals aren't
  affected, because they always write the aggregation. Proposal: `sum` for
  numeric columns and `none` for IDs, years and text, as Desktop does (check
  what Desktop infers for year-like integers), with an argument to override.
  It changes the model snapshots.
  **Correction (2027-01-02):** `none` is deliberate. The Tabular Editor Best
  Practice Analyzer in CI fails on "Do not summarize numeric columns"
  (BUGS_FOUND_BY_TESTS.md #24), which is why numeric columns were changed from
  `sum` to `none`. Changing back means relaxing or overriding that BPA rule in
  `.github/bpa/`. It's a trade-off between BPA's advice (explicit measures,
  no implicit sums) and Desktop's drag-and-drop behaviour, so it needs a
  decision from the user.
- [ ] **43. Renaming the Sankey docs page changes its address (GitHub issue #34).**
  Decide on a Quarto `aliases:` redirect, check what `quarto publish` leaves on
  gh-pages, and check links after the first publish from main.

### Deferred: tooling to turn dashboard diffs into functions (no AI in the loop)

*(2027-01-01: replaced by Part 6, which records the decisions.)*

Goal: record a feature once or twice in Desktop and have tools produce the
powerbpy function, its tests and its docs.
1. **Normalising diff** (`pbip-diff`): compare two .pbip folders structurally.
   Ignore GUIDs, lineage tags, positions, key order and Desktop's TMDL style
   (unquoted names, compatibilityLevel 1606). Print a per-visual change list.
   It could also be a git diff driver (`.gitattributes diff=pbir`).
2. **Template learning from 2+ examples**: record the same feature with
   different inputs. Values that stay the same are the template; values that
   differ become parameters, typed by their literal kind (colour, `12D` number,
   `'text'`, column reference).
3. **Declarative specs + generator**: one YAML/JSON spec per feature (template,
   parameter to JSON path, type, default, check, docstring). It generates the
   `add_*` method on top of `_pbi_json`/`set_object`, its unit tests and
   snapshots. Step 2 writes the spec; a person edits names and wording.
4. **Schema and theme driven catalog**: Microsoft's PBIR schemas
   (`tests/schemas`) and the template theme's `visualStyles` (35 visual types)
   list every object and property. Use them for typed builders and to check
   that specs only use real properties.
5. **Dashboard to code exporter** with an `add_raw_visual(json)` fallback:
   needs a real `Dashboard.load()` (item 40). The fallbacks are a ranked list
   of what to generate next.
6. **Corpus mining**: count visual types and properties in public PBIP repos
   and Microsoft samples (licences permitting) to set priorities and get more
   examples.
7. **Automatic checks per generated function**: build, then compare with the
   recorded Desktop example (no difference after normalising), schema check,
   Desktop CI render with expected text and a baseline screenshot.
8. **Scripted recording**: a command creates a baseline project, opens Desktop,
   waits for one change and a save, and stores `examples/<feature>/{before,after,after2}`.
Suggested order: 1 with the generic property layer (37, done), then 8 + 2, then
3 checked by 4 and verified by 7, and 5 once 40 is done.


## Part 6: pbipgen, turning Desktop changes into powerbpy functions (decided 2027-01-01)

A developer tool (not shipped in the wheel) in `tools/pbipgen/`. Its job: record a
feature made in Power BI Desktop, compare the saved project files, and generate
the powerbpy code and tests, with no AI in the loop.

### Decisions (interview of 2027-01-01)
| Topic | Decision |
|---|---|
| Targets | All of them eventually. First: new visual types (starting with a **line chart**) and settings on existing visuals; then page-level features and model changes |
| Users | Developer tool for the maintainer only |
| Output | Full method + docstring + tests, reviewed as a pull request |
| Recordings | Saved, closed project snapshots: the tool compares the JSON/TMDL files, not screens. It asks for as many recordings as it needs to classify every value |
| Baseline | A powerbpy-built dashboard |
| Storage | `tools/pbipgen/recordings/<feature>/`. *Changed 2027-01-01:* full project snapshots (`NN-<label>/project/`) and `work/` stay local (git-ignored), because they contain the local CSV path (with the Windows user name) and can be re-recorded; with one or two development computers, committing them isn't worth it. The diffs (`changes.patch.json`, `changes.txt`, `report.html`), `session.json` and the noise list are committed, with the home folder written as `~`. Options considered for the path: a placeholder in snapshots, a fixed data folder, a Power Query data-folder parameter (a possible powerbpy feature later), accepting it |
| Noise | Learned from **no-op saves** (open in Desktop, save, change nothing). Every finding is added to a generated running list (`tools/pbipgen/noise/learned.json` + `LEARNED.md`). That list later becomes an editable rules file, then built-in rules |
| Diff output | Readable change list, git diff driver (textconv), RFC 6902 JSON patch, HTML report (with screenshots when taken) |
| TMDL | Parsed from the start, so model changes are recognised and Desktop's TMDL rewrites are normalised |
| API style | C: generated shared setters (`set_legend`, `set_data_labels`, ...) as the engine, plus thin `add_<visual>()` wrappers |
| Naming | A maintained mapping file (`names.yaml`, e.g. `categoryAxis.titleText -> x_axis_title`); the tool proposes names for unmapped properties |
| Unknown properties | Kept as raw JSON defaults in the generated code and listed in the PR |
| Merge checks | All four: round-trip against the recording; schemas + unit/snapshot tests; Desktop render in CI; opens in Desktop and survives a save with only known noise |
| Running | Both: local command for the Desktop steps; CI regenerates and checks when recordings/specs change |
| Source of truth | Specs + hooks: generated files are never edited by hand (CI fails if stale); custom logic lives in hand-written hook files the generator never touches |
| Existing visuals | Moved to generated code gradually, once each passes the round-trip and Desktop checks; public names kept through the wrappers |

### How a recording session works
1. `00-baseline`: powerbpy builds a small dashboard (data + an empty page).
2. `01-noop`: Desktop opens it, refreshes, saves and closes with no change. The
   difference from `00` is Desktop's noise. It is added to the running list.
3. `02-<label>`, `03-<label>` ...: you make one change in Desktop and save. The
   tool takes a screenshot, closes Desktop and diffs against the previous
   snapshot. Both sides are now Desktop-saved, so the diff is the feature
   itself.
4. (Phase 2) The classifier compares the variations. Values that differ become
   parameters, values that stay the same become the template, and anything it
   can't classify prompts another recording.

### Phases
- [x] **Phase 1: recorder + normalising diff** (2027-01-01, `tools/pbipgen/`,
  `tests/unit/test_pbipgen.py`). Includes:
  - a TMDL parser that normalises the quoting Desktop changes
  - a project loader and a structural diff with JSON pointers
  - noise learned from no-op saves, kept in `noise/learned.json` and
    `LEARNED.md`
  - a change list, RFC 6902 patches and an HTML report
  - a `textconv` diff driver and `install-diff-driver`
  - `record <feature> new | noop | <label>`, which waits for Desktop to close
  Not yet tried with real Desktop saves; the first real noop will fill the
  noise list. Screenshots are only added by hand (`--screenshot`).
- [x] **Phase 1b: automatic no-op saves** (2027-01-01, at the user's request: "the
  no-op save should be done automatically every time"). `noop_save.ps1`:
  - opens Desktop, waits until the engine has loaded the model, clicks Save,
    waits for the files to stop changing, and closes only the Desktop it
    started
  - takes about 40 s
  `record <feature> new` runs one after the baseline, and every change step
  runs one first, so each change is compared with a project Desktop has just
  saved (`--no-noop` skips it). The user only makes the actual changes.
  `.pbi/localSettings.json` is skipped like `cache.abf`: it holds an encrypted,
  per-user `securityBindingsSignature`, and Desktop's own .gitignore excludes
  it.
  First real no-op save of a powerbpy project (Desktop 2.161, line_chart/01-noop).
  It made 12 changes, all in `noise/LEARNED.md`:
  - report, page and pbism schema upgrades (report 3.5.0, page 2.2.0, pbism
    4.2)
  - compatibilityLevel 1567 to 1606
  - removed: `PBIDesktopVersion`, `layoutOptimization`, empty page `objects`,
    the empty `RegisteredResources` package, `datasetReference.byConnection:
    null`
  - added: `linguisticSchemaSyncVersion: 2`, `settings.useEnhancedTooltips:
    false`
  - `reportVersionAtImport` changed from "5.59" to an object
  Writing these in Desktop's form (a later template update) would shrink the
  noise, and keeps the template current (item 39).
- [ ] **Phase 2: classifier + specs**: compare 2+ variations; type the values
  (colour, number, text, column reference, boolean); ask for more recordings
  when values are ambiguous; write a YAML spec; `names.yaml` with proposed names.
- [ ] **Phase 3: generator**: setters on `_Visual` built on `_pbi_json`;
  `add_<visual>` wrappers; hooks in `_custom/`; unknown properties kept as raw
  defaults; generated unit/snapshot tests; "do not edit" headers.
- [ ] **Phase 4: verification**: round-trip (generated output == recording
  after removing learned noise); schema checks; Desktop CI render; no-op save of
  the generated output shows only known noise; CI job that regenerates and fails
  if the generated code is stale.
- [ ] **Phase 5: features**: line chart, then legend / data labels / axes
  setters; then move the existing visuals over; then page-level and model
  features.

### Feature 1: line chart (branch `line-chart`, recordings/line_chart)

Recorded so far (Desktop 2.161, baseline = sales CSV + empty page):
| Step | What | Result |
|---|---|---|
| 00-baseline | powerbpy baseline, data cached (`--refresh`) | |
| 01-noop | automatic no-op save | 12 noise changes learned |
| 02-noop | automatic no-op save | 0 changes: Desktop's output is stable after one save |
| 03-add-line-chart | line chart with Name on the axis | one new visual.json; the sales column went to **Series** (Legend), not Y (see 44) |
| 04-noop | automatic no-op save | 0 changes |
| 05-y-axis-sum | column moved to Y, set to Sum | Y projection with `Aggregation` Function 0, default sort descending by Y, the field's filter becomes an aggregation filter |
| 06-noop | automatic no-op save | 0 changes |
| 07-legend-field | Starting Size in the Legend well | only a `Series` projection (same JSON as `series_var`) and a Categorical filter; the sort is unchanged |
| 08-noop | automatic no-op save | 0 changes |
| 09-legend-position-bottom-right | Legend position from Top Left (default) to Bottom Right | only `objects.legend[0].properties.position = 'BottomRight'`: Desktop writes just the changed property |
| 10-noop | automatic no-op save | 0 changes |
| 11-markers-on | Format visual > Markers on | `objects.lineStyles[0].properties.showMarker = true`: markers are in **lineStyles**, not the `markers` object (which only has marker border, rotation and transparency) |
| 12-noop | automatic no-op save | 0 changes |
| 13-data-labels-on | Format visual > Data labels on | `objects.labels[0].properties.show = true` |
| 14-noop | automatic no-op save | 0 changes |
| 15-data-labels-thousands | Data labels > Value > Display units = Thousands; Data labels > Minimum offset Auto to 0 | `labelDisplayUnits = 1000D`, `minimumOffset = 0D`, and `optimizeLabelDisplay = false` ("Auto" offset = optimize on; the UI can't set it back to Auto). **Whole numbers are written with `D` too**, like other numbers |
| 16-noop | automatic no-op save | 0 changes |
| 17-line-width-5 | Lines > Width = 5 | `lineStyles.strokeWidth = 5D`, merged into the lineStyles entry that already held showMarker |
| 18-noop | automatic no-op save | 0 changes |
| 19-secondary-y | Legend field removed, Sales Last 180 Days in Secondary y-axis (Sum) | **Desktop refuses a secondary y-axis field while Legend has one**. Writes a `Y2` well shaped like `Y` (same CountNonNull queryRef quirk); sort unchanged; the legend's filter became an Advanced aggregation filter |
| 20-noop | automatic no-op save | 0 changes |
| 21-y-axis-range | Y-axis > Range: Minimum 0, Maximum 5000 | `valueAxis.start = 0D`, `valueAxis.end = 5000D` (the object powerbpy already uses for the axis title) |
| 22-noop | automatic no-op save | 0 changes |
| 23-x-axis-font-size-14 | X-axis > Values > Text size 14 | `categoryAxis.fontSize = 14D`: the first recorded font size, in the format every setter already writes |
| 24-noop | automatic no-op save | 0 changes |
| 25-line-color-one-series | Lines > Series: Sum of Sales Last 180 Days > Color, a preset | **`dataPoint.fill`** (not lineStyles), selector `{"metadata": <the series' queryRef>}`; a preset is `ThemeDataColor` ColorId 5, Percent -0.25 |
| 26-noop | automatic no-op save | 0 changes |
| 27-legend-instead-of-secondary-y | Y2 field removed, Starting Size in Legend | Y2 well removed, Series well added (same shape as step 07); the filter entry changed to Starting Size; **Desktop dropped the step 25 dataPoint entry itself**, because its series was gone |
| 28-noop | automatic no-op save | 0 changes |
| 29-legend-series-color-large | Lines > Series: Large > Color, custom hex #4F6D89 | `dataPoint.fill` as a hex Literal (the form powerbpy writes); selector `{"data": [{"scopeId": Comparison(Equal, Starting Size, 'Large')}]}` |
| 30-noop | automatic no-op save | 0 changes |
| 31-legend-series-large-dashed | Lines > Series: Large > Line style: Dashed | a second `lineStyles` entry, `lineStyle = 'dashed'`, with the step 29 data selector, after the whole-chart entry |
| 32-noop | automatic no-op save | 0 changes |
| 33-secondary-y-instead-of-legend | Starting Size removed from Legend, Sales Last 180 Days in Secondary y-axis | Y2 back, but **Desktop chose Count: Function 5 (CountNonNull), queryRef `CountNonNull(...)`, label "Count of ..."**. Desktop **kept** the Large line's dataPoint and lineStyles entries this time (step 27 dropped an orphaned one) |
| 34-noop | automatic no-op save | 0 changes |
| 35-secondary-y-axis-range | Secondary y-axis > Range: Minimum 0, Maximum 5 | a separate **`y2Axis`** object: `secStart = 0D`, `secEnd = 5D` (the valueAxis names with a "sec" prefix, as the schema lists) |

Findings:
- powerbpy's existing `add_chart(chart_type="lineChart")` writes the same
  query as Desktop: Category, Y, the aggregation and the default sort are
  identical (`tests/unit/test_line_chart.py` replays the committed patches and
  compares).
- Desktop kept `queryRef: "CountNonNull(...)"` after the field was changed to
  Sum (left over from how it was first added); powerbpy's `"Sum(...)"` is the
  consistent form.
- Desktop also writes `filterConfig` with one filter per field (Categorical
  for columns, Advanced for aggregates) and random 20-hex names. powerbpy
  doesn't write these; the visual works without them. They'd be needed once
  powerbpy supports visual-level filters.
- Desktop writes visualContainer schema **2.16.0** (newer than anything
  published; see 39).

Done (2027-01-01):
- [x] `page.add_line_chart()`: a thin wrapper over `add_chart("lineChart")`
  with Sum as the default, axis titles defaulting to the column names, and
  `series_var` for the Legend well.
- [x] `series_var` on `add_chart()` (the JSON shape is from step 03).
- [x] `tools.pbipgen.diff.apply_patch()`, so tests can rebuild Desktop's JSON
  from committed recordings (the first round-trip check of Phase 4).

Next recordings (one change per step; two values each, so Phase 2 can tell
parameters from constants):
1. [x] `legend-field` (step 07): confirms `series_var`.
2. [x] `legend-position-bottom-right` (step 09). A second value isn't needed:
   Microsoft's report theme schema lists all the values (below).
3. [x] `markers-on` (step 11). `lineStyles` also holds markerShape,
   markerSize, markerColor and the line settings (strokeWidth, lineStyle
   solid/dashed/dotted, lineChartType linear/smooth/step, strokeColor,
   areaShow). Only lineChart, the area charts and the two line/column combo
   charts have it.
4. [x] `data-labels-on` (step 13) and `data-labels-thousands` (step 15).
   `labels` has about 70 properties (value, title and detail labels,
   background, leader lines). Step 15 settled the integer format: Desktop
   writes `1000D`. So `_pbi_json.literal()`'s default `D` suffix is right for
   visual formatting numbers, and `L` stays only where a recording shows it
   (shape rotation angle). Desktop's UI labels sections differently from the
   schema's property names; finding a setting through the Format pane's
   search box works best when giving instructions.
5. [x] `line-width-5` (step 17). Style, interpolation, color and shade area
   come from the schema (lineStyle solid/dashed/dotted, lineChartType
   linear/smooth/step, strokeColor, areaShow). Per-series line settings (with
   a selector) are not covered yet.
6. [x] `secondary-y` (step 19): it stays a `lineChart` with a `Y2` well.
   Formatting the secondary axis (`y2Axis` object) isn't recorded yet.
7. [x] `y-axis-range` (step 21).
8. [x] `x-axis-font-size-14` (step 23).
9. [x] `line-color-one-series` (step 25): per-series settings use a
   `{"metadata": queryRef}` selector.
10. [x] `legend-instead-of-secondary-y` (step 27) and
   `legend-series-color-large` (step 29): a legend value's line uses a data
   selector (field = value).
11. [x] `legend-series-large-dashed` (step 31): one line's style is a
   lineStyles entry with that line's selector. Not recorded yet: which other
   lineStyles properties Desktop offers per line (width, markers are
   assumed), numeric or date legend values.
12. [x] `secondary-y-instead-of-legend` (step 33) and
   `secondary-y-axis-range` (step 35): the secondary axis is `y2Axis`.
**Microsoft's report theme schema lists every formatting option.**
`reportThemeSchema-<version>.json` in github.com/microsoft/powerbi-desktop-samples
("Report Theme JSON Schema", one file per Desktop release; 2.161 matches our
Desktop) has, for each visual type (`visual-lineChart` ...), every object
(legend, markers, labels, lineStyles, categoryAxis, valueAxis, y2Axis ...)
and every property, with its type, range and the allowed values with display
names. For line charts: `legend.position` is one of Top, TopCenter, TopRight,
Bottom, BottomCenter, BottomRight, Left, LeftCenter, Right, RightCenter;
`fontSize` is 8-60. So:
- one recording per setting is enough to learn the JSON shape; the schema
  gives the types, ranges and choices, which Phase 2 would otherwise have to
  learn from two or more recordings
- Phase 3 can write validation and docstrings from it (4 in the deferred
  list)
- it should be fetched per Desktop version into a cache, not committed
  (1.4 MB)

Done (2027-01-01):
- [x] `chart.set_legend(show, position, show_title, title_text, font_size,
  font_color, bold, italic, underline)`: it writes only the settings passed,
  merges with earlier calls and returns the chart. `add_line_chart()` has
  `show_legend` and `legend_position`. It checks values against the schema.
  `tests/unit/test_line_chart.py` checks the position against step 09.
- [x] `_Visual.update_object()` (merge into an object) and `_Visual._rewrite()`
  (write visual.json again after a setter).
- [x] `chart.set_markers(show, shape, size, color)` (lineStyles) and
  `add_line_chart(show_markers=)`. It refuses chart types without lineStyles.
  showMarker is checked against step 11; shape, size and color follow the
  schema and the JSON shape already recorded for legend values.
- [x] `chart.set_data_labels(show, position, display_units, decimal_places,
  minimum_offset, font_size, color, bold, italic, underline)` and
  `add_line_chart(show_data_labels=)`. Display units by name (Auto, None,
  Thousands ... Trillions); minimum_offset also writes
  optimizeLabelDisplay = false, as Desktop does. Step 15 is matched exactly.
- [x] `chart.set_lines(width, style, interpolation, color, shade_area)` and
  `add_line_chart(line_width=)`. Width is matched against step 17; only line,
  area and line/column combo charts accept it (shared check with
  set_markers).
- [x] `secondary_y_axis_var` (+ aggregation, default Sum) on
  `add_line_chart()` / `_Chart`: refused with `series_var` and on non-line
  charts, as Desktop does. Matches step 19; the whole chart after step 19
  (query and formatting) matches Desktop.
- [x] `chart.set_y_axis(start, end, show, show_title, title_text,
  display_units, decimal_places, log_scale, invert, show_gridlines,
  font_size, color)` (valueAxis; any chart) and `add_line_chart(y_axis_start=,
  y_axis_end=)`. The range matches step 21; merging keeps the axis title
  powerbpy writes.
- [x] `chart.set_x_axis(axis_type, start, end, show, show_title, title_text,
  concatenate_labels, display_units, decimal_places, invert, show_gridlines,
  font_size, color)` (categoryAxis; any chart). The checks shared with
  set_y_axis() are in `_axis_properties()`. Font size matches step 23, and a
  test checks that every setter writes font sizes in that format.
- [x] `chart.set_series_color(series, color)`: dataPoint.fill with the
  series' queryRef as selector. `_Visual.update_object(selector=)` merges per
  selector. Matches step 25 except the fill value: Desktop wrote a theme
  color. On legend charts (step 29) `series` is a legend value (text only;
  number/date values aren't recorded) and the entry matches Desktop exactly.
- [x] `set_lines(series=)` and `set_markers(series=)`: one line's settings,
  with the selector set_series_color() uses (now `_Chart._series_selector()`).
  `set_lines(color=, series=)` is refused: one line's color is in dataPoint.
  The lineStyles list matches step 31 exactly.
- [x] Step 33 explains the "CountNonNull quirk" of steps 05 and 19: Desktop
  defaults numeric columns (summarizeBy none, item 44) to Count, which is
  CountNonNull, and keeps that queryRef after the user picks Sum. Value
  labels now say "Count of ..." for CountNonNull (`chart._display_name()`),
  as Desktop does; the step 33 query matches exactly.
- [x] `chart.set_secondary_y_axis(start, end, show, show_title, title_text,
  display_units, decimal_places, log_scale, font_size, color)` (y2Axis,
  "sec" names; every name checked against the schema) and
  `add_line_chart(secondary_y_axis_start=, secondary_y_axis_end=)`. Refused
  without a secondary value. Matches step 35 exactly.
- [x] **`"Count"` now means Desktop's Count** (the user's decision,
  2027-01-02, on branch `column-chart`): Function 5 (CountNonNull), queryRef
  `CountNonNull(...)`, label "Count of ...". It wrote Function 2 before,
  which Desktop never writes. `"CountNonNull"` writes the same. This changes
  what existing `add_chart(..., y_axis_var_aggregation_type="Count")` calls
  write; no snapshot used it.
  **Decision (user, 2027-01-02): colors in powerbpy's API are hex codes
  only; no theme colors.** A theme-color option was added and then removed.

Remaining before merging `line-chart`:
- [x] Page 5 of the test dashboard has a line chart (secondary y axis,
  markers, data labels in thousands, width 4). Snapshot added; the Desktop
  test expects its title on the canvas. The old `page5.png` baseline (an
  empty page) was removed; approve the new one from CI.
- [x] Docs: `docs/example_dashboards/Line Chart/line_chart.qmd`, and
  `chart._Chart` in the reference (the setters). Built locally:
  quartodoc 0.11.1 crashes with griffe 2, so the docs workflow pins
  `griffe<2`.
- [x] Merge into `succum-to-claud` (the user's choice), not main.
- [x] Coverage 100% (`tests/unit/test_rare_paths.py`), which found bug 27.
- [x] Page 5 baseline approved (run 53167907198); merged (0e767e7).

Whole-chart check: `test_whole_recorded_chart_matches_desktop` builds
everything recorded through step 13 in one `add_line_chart()` call and
compares with Desktop's saved visual: the query and every formatting object
match (only the axis titles differ, because they weren't typed in Desktop).

From these: the shared setters (`set_legend`, `set_markers`,
`set_data_labels`, `set_lines`), written by hand on `_Visual`/`_Chart` with
`_pbi_json` until the Phase 3 generator can write them; `add_line_chart()`
then gains matching arguments.

### Feature 2: column and bar charts (branch `column-chart`, recordings/column_chart)

Chosen by the user on 2027-01-02 (over pie/donut, matrix, or improving an
existing visual). Goal: `add_column_chart()` / `add_bar_chart()` as thin
wrappers like `add_line_chart()`, reusing the `_Chart` setters (legend, data
labels, axes, series colors), each checked against a recording.

Plan:
1. [x] `new --refresh` (00, 01): the same baseline as line_chart. The
   first no-op save made the same 12 changes, all already in the learned
   noise list.
2. [x] `add-clustered-column-chart` (03; the user also enlarged the
   visual): `visualType: clusteredColumnChart`; the value went to Y (unlike
   line step 03) as Count (Function 5). `add_chart(chart_type=
   "clusteredColumnChart", ..., "Count")` matches the query exactly.
   The schema shows `columnChart` / `barChart` are the **stacked** charts,
   so the test dashboard's page 1 `columnChart` is a stacked column chart
   (it looks the same with one value).
3. [x] `change-to-stacked-column` (05): only `visualType` changed
   (clusteredColumnChart -> columnChart; Desktop also regenerated the
   filters' random names). So the layouts differ only in visualType, and
   the stacked type name is confirmed. Bar charts aren't recorded; their
   types come from the schema.
4. [x] `space-between-categories` (07, 66%): `categoryAxis.innerPadding =
   66L`, **a whole-number literal (L)**. The suffix is per property and
   the schema's type doesn't predict it: labelDisplayUnits is an integer in
   the schema but Desktop wrote 1000D. `chart.set_columns(
   space_between_categories=)` writes L.
   `y-axis-decimal-places` (09, value 2): `valueAxis.labelPrecision = 2L`.
   The risk was real: powerbpy wrote decimal places with D (bug 28). Every
   decimal_places setting now writes L (`chart._whole_number()`); page 5's
   snapshot changed from 0D to 0L.
   `change-to-100-percent-stacked-bar` (11; the user meant the 100% stacked
   column icon, next to it): only visualType changed, to
   `hundredPercentStackedBarChart`. So bar charts keep the column charts'
   wells and query.
   `change-to-100-percent-stacked-column` (13):
   `hundredPercentStackedColumnChart`, only visualType changed.
   `change-to-clustered-bar` (15): `clusteredBarChart`. All six layouts are
   now recorded except the stacked bar chart (`barChart`), whose name
   follows the same pattern as the recorded `columnChart`.
5. [ ] Other column-only settings (schema): `layout` (clusteredGapSize, clusteredGapOverlaps,
   seriesOrderReversed ...), `dataPoint` borders and rounded corners
   (cornerRadius ...), one column's color (dataPoint, like line step 25).
6. [ ] Check the shared setters against column recordings (legend, labels,
   axes), then the test dashboard, docs page and Desktop CI render, as for
   the line chart.

Done:
- [x] `page.add_column_chart()` and `page.add_bar_chart()` with
  `layout="clustered" | "stacked" | "100% stacked"` (visualTypes in
  `page.COLUMN_CHART_TYPES` / `BAR_CHART_TYPES`; only clustered column is
  recorded so far), series_var, legend, data labels and y axis range
  arguments; shared code in `_Page._add_bar_family()`.
  `tests/unit/test_column_chart.py`.

## Part 4: The committed `test_dashboard/` sample

- [x] **Removed.** `git rm -r test_dashboard`, and `test_dashboard/` is ignored
  again in `.gitignore`, so local builds and manual Desktop experiments
  aren't committed. The assessment below is kept for the record.

### CI changes possible now that the folder is gone (proposals; not made)

None of these are required. Every workflow still works, because deleting a
folder that doesn't exist is harmless. They are clean-ups:

- [x] **`tests.yml` (`build-test-dashboard` job):** drop `rm -rf test_dashboard`
  and its comment.
- [x] **`validate-report.yml`:**
  - drop `rm -rf test_dashboard` in `build`;
  - the `built/test_dashboard` download path in `fab-inspector` and
    `tabular-editor-bpa` was only a workaround and could go back to
    `test_dashboard`. Keeping `built/` is also fine and protects against a
    future committed copy. *(Kept `built/`; comment updated.)*
- [x] **`pbi-desktop-screenshots.yml`:** drop the `Remove-Item` guard in "Build the
  test dashboard".
- [x] **`pbi-service-export.yml`:** drop `rm -rf test_dashboard`.
- [x] **Guard against it coming back:** a short step in `pylint.yml` (or a pytest
  test) that fails if `git ls-files test_dashboard` is non-empty, since a
  stale committed copy confused CI before. *(Step in `pylint.yml`'s ruff job.)*
- [-] **One shared build step:** *(Not done: the build takes seconds, the Desktop job must rebuild anyway, and a reusable workflow ties together workflows that now run independently.)* four workflows each build the dashboard.
  - A reusable workflow (`.github/workflows/build-dashboard.yml`, `workflow_call`)
    could build it once and upload `test-dashboard-<sha>`.
  - The others then `needs:` it and download the artifact, so every job
    checks the exact same files.
  - Caveat: the Desktop job runs on Windows, and the CSV paths inside the
    model are absolute. It must rebuild locally or rewrite the paths, so keep
    its own build step.
- [-] **Docs:** *(not needed)* the example code in
  `docs/example_dashboards/Test Dashboard/Testing Dashboard.qmd` is unaffected.
  Optionally add a line pointing readers to the `test-dashboard-<sha>` CI
  artifact, or to running `python src/test_script_prod.py`, to get a copy.

### Original assessment


**Assessment: no. Nothing needs it.**

| Possible use | Needs the committed folder? | Evidence |
|---|---|---|
| Tests | No | Every test builds its own dashboard in a temporary folder (`tests/conftest.py`, `tests/scenarios.py`). The golden copies live in `tests/snapshots/`. |
| CI workflows | No | `tests.yml`, `validate-report.yml`, `pbi-desktop-screenshots.yml` and `pbi-service-export.yml` all delete it or build into another folder first. Two jobs had to work around it (`built/test_dashboard`), so it was getting in the way. |
| Generated docs (Quarto) | No | The docs only mention `test_dashboard` as a name in example code (`docs/example_dashboards/Test Dashboard/Testing Dashboard.qmd`, `docs/reference/*.qmd`). Their images come from `docs/assets/images/`, and nothing links to the folder. `quartodoc` builds from `src/`. |
| Package build | No | The wheel only includes `src/powerbpy`. |
| Your manual workflow | Possibly | Its history ("premanual change", "post manual changes", "change fill color", January 2026) suggests you build it, edit it in Power BI Desktop, and diff to learn what Desktop writes. That needs a local folder, not a committed one. |

**The case for deleting it (not done; your decision):**
1. **It's stale and wrong.** It was built with the old code (pandas 2 era), so it
   still has every bug fixed in Part 1: `ref table DataTable`, the model
   `.platform` named `blank_template`, summing numeric columns, `Encoding=1252`,
   and the placeholder slicer filter. Anyone opening it sees the old behaviour.
2. **It can't be rebuilt reproducibly.** Its M code points at
   `C:\Users\rshea\coding_projects\powerbpy\examples\data\…`, so it only refreshes
   on your machine and publishes your local folder layout.
3. **It duplicates the snapshots.** `tests/snapshots/full_test_dashboard/` is the
   reviewed, normalised record of what the code generates, and it stays in step
   with the code. The sample doesn't, so the two can disagree.
4. **It adds CI workarounds and noise.** Every workflow has to delete it or avoid
   it, and every regeneration produces a large diff of UUIDs.
5. **Better sources exist.** CI already uploads a freshly built dashboard on
   every push (`test-dashboard-<sha>` artifact from `tests.yml`), which anyone
   can download and open.

**If you'd rather keep a committed copy, ways to rebuild it automatically:**
- **On the Windows runner:** a `workflow_dispatch` (or post-merge on `main`)
  job on `windows-latest` that:
  1. runs `python src/test_script_prod.py`;
  2. optionally opens it in Power BI Desktop with the screenshot script so
     Desktop normalises the files;
  3. commits the result with `stefanzweifel/git-auto-commit-action`.

  The paths would then be `D:\a\powerbpy\powerbpy\examples\data\…` (the runner's
  checkout), which is no better than yours for other people.
- **Portable paths (better):** add an option to `build_test_dashboard` that
  writes the CSV path as a Power Query **parameter** (e.g. `DataFolder`) instead
  of a hard-coded absolute path. Anyone opening the sample sets the parameter
  once.
  - This needs a small library feature: `add_local_csv(..., path_parameter="DataFolder")`
    writes `File.Contents(DataFolder & "colony.csv")` and adds an `expression DataFolder`
    to the model.

**Suggested next step:**
- Add `test_dashboard/` back to `.gitignore` (it's there, commented out, at line
  189), so local builds and manual Desktop experiments stay out of git.
- Delete the committed copy once you're happy that the CI artifact and
  `tests/snapshots/` cover what you used it for.
