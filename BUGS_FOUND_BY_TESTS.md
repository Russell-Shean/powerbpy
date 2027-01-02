# Bugs found by the new tests

Found on branch `succum-to-claud` (2026-12-18).

**Status: all fixed** (1-26 on the same branch, 27 on `line-chart`, 28 on `column-chart`); see `CLAUDE_PLAN.md` for what was
changed for each item.
The bugs in section 1 are marked `xfail(strict=True)` in the test suite; their
descriptions also live in `tests/known_bugs.py`. Sections 2 and 3 were found by
CI and by the report validators.

## 1. Library bugs found by the test suite

### Critical: produce broken dashboards or crash

1. **pandas 3 drops text and date columns from the model.** pandas 3 reads text
   as the `str` dtype and dates as `datetime64[us]`. `_DataSet._create_tmdl`
   (`src/powerbpy/data_set.py`) only handles `object` and `datetime64[ns]`, so
   every text and date column is silently left out of the TMDL. Visuals that use
   them (map locations, slicers, table text columns, Sankey nodes) point at
   columns that do not exist. CI installs pandas 3 on Python 3.11+.
2. **Loading your own TMDL file always fails and deletes the original.**
   `add_tmdl(data_path=...)` (`dataset_tmdl.py`) moves the file into the model
   with `shutil.move` and then reads it from its old location, which raises
   `FileNotFoundError`.
3. **The default date table is registered under the wrong name.**
   `add_tmdl(add_default_datetable=True)` sets the name to `DataTable`, but the
   table is called `DateTable`. `model.tmdl` (`ref table DataTable`), the
   `PBI_QueryOrder` annotation and `diagramLayout.json` all point at a table
   that does not exist.
4. **The default date table can't be added to a new dashboard.** It copies into
   `definition/tables/` without creating that folder, so it fails unless a CSV
   was added first.
5. **A shape map with static bins and a legend crashes.**
   `add_shape_map(static_bin_breaks=..., add_legend=True)` calls
   `add_text_box(text_box_id=...)`, which is not a valid argument, so it raises
   `TypeError`.
6. **The semantic model's `.platform` changes are written to the report's
   `.platform`.** `Dashboard.create()` (`dashboard.py`, around line 182) uses
   `platform_file_path` where it should use `sm_platform_file_path`. The report
   ends up with the model's logicalId, and the model keeps displayName
   `blank_template` and the template's logicalId.

### Wrong output

7. **Chart aggregation is always Sum.** `_Chart` writes Aggregation
   `Function: 0` whatever `y_axis_var_aggregation_type` says (Avg should be 1,
   Count 2, Min 3, Max 4).
8. **`column_widths` on tables is ignored.** `_Table` loops over the empty
   `columnWidth` list instead of appending to it.
9. **Apostrophes aren't escaped in literals.** Text placed in `'...'` literals
   (button labels, alt text, titles, column names in TMDL) is not escaped, so
   `Don't` produces a malformed value. It should be written as `'Don''t'`.
10. **A CSV file name with a space produces invalid TMDL.** The table name comes
    from the file name and is written unquoted (`table my data`).
11. **Shape files are registered again on every use.** Each `add_shape_map()`
    call appends its shape file to `report.json`'s RegisteredResources, even if
    it is already registered. Background images check for this; shape maps
    don't.
12. **`get_measures_list()` leaves out most measures.** It only finishes a
    measure when it reaches a `formatString:` line, so measures without one are
    skipped.

### Validation and error-handling gaps

13. **A rejected visual can't be retried.** `_Visual` creates the visual's
    folder before subclasses validate their arguments. When a button or Sankey
    chart rejects its arguments, the folder is left behind and that `visual_id`
    can never be used again.
14. **`load_page()` doesn't check the page exists.** It silently creates an
    empty page folder that is not in `pageOrder`.
15. **`get_measures_list()` crashes on a dashboard with no tables.** It raises
    `FileNotFoundError` instead of reporting "Measures not found".
16. **Markdown export of `get_measures_list()` needs an undeclared package.**
    It uses `DataFrame.to_markdown()`, which needs `tabulate`, but powerbpy does
    not list `tabulate` as a dependency.
17. **`True`/`False` are accepted as sizes and positions.** The integer checks
    use `isinstance(value, int)`, and `bool` is a subclass of `int`.
18. **The "must be an integer" error shows the value, not the argument name.**
    For example: "The 1.5 variable must be an integer".
19. **Colours aren't validated.** Values such as `"red"` or `"#12345"` are
    accepted and written to the report.
20. **The shape map's missing-dataset error prints a literal placeholder.**
    The message is missing its `f` prefix, so it prints `{dataset_name}`
    literally.

### Azure blob CSV

21. **`warnings=True` crashes `add_blob_csv`.** The `warnings` argument
    shadows the `warnings` module, so passing `storage_account_key` with
    `warnings=True` raises `AttributeError`.
22. **Blob paths are turned into local paths.** `_DataSet` makes every
    `data_path` an absolute local path, so `_BlobCsv` asks Azure for something
    like `/home/user/folder/file.csv` instead of `folder/file.csv`.
27. **`add_blob_csv(sas_url=...)` never used the SAS URL** (found 2027-01-02
    while closing the last coverage gaps; fixed on `line-chart`). With the
    default `use_saved_storage_key=False`, the interactive browser login was
    checked first and demanded a `tenant_id`. With `use_saved_storage_key=True`,
    combining it with `sas_url` is an error. So the branch that reads from the
    SAS URL could never run. The SAS URL is now checked first.
    `tests/unit/test_rare_paths.py::test_blob_sas_url_reads_the_url`.
28. **Decimal places were written as decimal numbers** (found 2027-01-02 by
    a pbipgen recording; fixed on `column-chart`). `decimal_places=` in
    `set_data_labels()`, `set_x_axis()`, `set_y_axis()` and
    `set_secondary_y_axis()` wrote `labelPrecision` as `2D`, but Desktop
    writes whole numbers: `2L` (tools/pbipgen/recordings/column_chart step
    09). Desktop still drew page 5 (`0D`) correctly, so it tolerated the
    value, but the report didn't match what Desktop saves. The suffix is
    per property, and the schema's type doesn't predict it.

## 2. Bugs found by CI

23. **powerbpy can't create a dashboard on Python 3.10 or 3.11.**
    `Dashboard.create()` (`dashboard.py:115`) calls
    `importlib.resources.as_file()` on the `dashboard_resources` folder.
    `as_file()` only accepts folders from Python 3.12. On 3.10 and 3.11 it
    raises `FileNotFoundError: MultiplexedPath(...) is not a file`, yet
    `pyproject.toml` declares `requires-python = ">=3.10"`. The old CI only ran
    the newest Python, so this went unnoticed. (CI run 50301203789: 389 failed
    on 3.11.)

## 3. Findings from the report validators

24. **Tabular Editor Best Practice Analyzer errors** (severity 3, which fails
    the job):
    - "Do not summarize numeric columns": 28 columns. Every numeric CSV column
      is written with `summarizeBy: sum`, and the bundled `DateTable.tmdl` has
      the same problem.
    - "Provide format string for measures": 12 of the shape map's measures.
25. **Tabular Editor Best Practice Analyzer warnings** (don't fail the job):
    whole-number formatting, "Hide fact table columns", "First letter of
    objects must be capitalized", and "Month (as a string) must be sorted".
26. **Fab Inspector warnings:** "Ensure charts use theme colours" flags visuals
    with hard-coded hex colours (charts, buttons, the map and its legend
    cards, the Sankey charts, the table and the shape). These are warnings, not
    errors.

## 4. Fixed in the test script, not in the library

- `src/test_script_prod.py` placed the explanation text box, the table and
  both Sankey charts partly outside the 1280×720 page. Their positions and
  heights were changed so they fit.
