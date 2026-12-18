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
  `sanky_chart.py`, `shape_map.py` and `background_image.py` with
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
- [ ] **Needs your decision:** whether to keep the committed `test_dashboard/` sample. CI no longer
  uses it, and it was built with pandas 2 and the old code. It also contains a
  path from your machine (`C:\Users\rshea\...`), so rebuilding it on Linux would
  break it for Windows; rebuild it on your machine or delete it.
- [ ] `CLAUDE.md` is still empty, as requested. Fill it in when you're ready (test
  commands, the known-bugs workflow, where plans live).
