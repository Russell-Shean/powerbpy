"""Bugs in powerbpy that the test suite has found but that are not fixed yet.

Tests that hit one of these are marked ``xfail(strict=True)``. When the bug is
fixed the test starts passing, strict mode turns that into a failure, and the
marker must be removed. That keeps this list honest.
"""

import pandas as pd
import pytest

PANDAS_3 = int(pd.__version__.split(".", 1)[0]) >= 3

SM_PLATFORM = (
    "Dashboard.create() writes the semantic model's .platform changes to the "
    "report's .platform (dashboard.py ~line 182 uses platform_file_path instead of "
    "sm_platform_file_path), so the model keeps displayName 'blank_template'"
)

DATETABLE_NAME = (
    "add_tmdl(add_default_datetable=True) registers the table as 'DataTable' "
    "(dataset_tmdl.py) but the table is named 'DateTable', so model.tmdl and "
    "diagramLayout.json point at a table that does not exist"
)

PANDAS3_TEXT_COLUMNS = (
    "pandas 3 reads text as the 'str' dtype and dates as 'datetime64[us]', but "
    "_DataSet._create_tmdl only handles 'object' and 'datetime64[ns]', so every "
    "text and date column is silently dropped from the model"
)

LITERAL_QUOTES = (
    "Text placed in DAX/M literals ('...') is not escaped, so an apostrophe "
    "produces a malformed literal"
)

UNQUOTED_TABLE_NAME = (
    "Table names come from the CSV file name and are written to TMDL unquoted, "
    "so a file name with a space produces invalid TMDL"
)

CHART_AGGREGATION = (
    "_Chart always writes Aggregation Function 0 (Sum), whatever "
    "y_axis_var_aggregation_type says"
)

COLUMN_WIDTHS_IGNORED = (
    "_Table loops over the (empty) columnWidth list instead of appending to it, "
    "so column_widths is silently ignored"
)

ORPHAN_VISUAL_FOLDER = (
    "_Visual creates the visual folder before subclasses validate their "
    "arguments, so a rejected visual leaves a folder behind and its visual_id "
    "can never be reused"
)

BLOB_WARNINGS_SHADOWED = (
    "_BlobCsv's `warnings` argument shadows the warnings module, so passing "
    "storage_account_key with warnings=True raises AttributeError"
)

CUSTOM_TMDL_MOVED = (
    "add_tmdl(data_path=...) moves the file into the model with shutil.move and "
    "then reads it from its old location, so loading a custom TMDL file always "
    "raises FileNotFoundError (and deletes the user's original file)"
)

DATETABLE_NEEDS_TABLES_FOLDER = (
    "add_tmdl(add_default_datetable=True) copies into definition/tables without "
    "creating it, so it fails unless a CSV was added first"
)

STATIC_MAP_LEGEND = (
    "add_shape_map(static_bin_breaks=..., add_legend=True) calls "
    "add_text_box(text_box_id=...), which is not a valid argument, so it raises TypeError"
)

LOAD_MISSING_PAGE = (
    "Dashboard.load_page() does not check the page exists; it silently creates "
    "an empty page folder that is not in pageOrder"
)

MEASURES_WITHOUT_TABLES = (
    "get_measures_list() raises FileNotFoundError when no table has been added "
    "yet, instead of reporting that no measures were found"
)

MEASURES_NEED_FORMAT_STRING = (
    "get_measures_list() only finishes a measure when it reaches a "
    "'formatString:' line, so measures without one are left out"
)

MARKDOWN_NEEDS_TABULATE = (
    "get_measures_list(export_type='markdown') needs the optional 'tabulate' "
    "package, which powerbpy does not declare as a dependency"
)

BOOL_ACCEPTED_AS_INT = (
    "Integer checks use isinstance(value, int), so True/False are accepted as "
    "sizes and positions"
)

INT_ERROR_NAMES_VALUE = (
    "The 'must be an integer' error shows the bad value instead of the argument "
    "name, e.g. 'The 1.5 variable must be an integer'"
)

BLOB_PATH_MADE_ABSOLUTE = (
    "_DataSet turns every data_path into an absolute local path, so _BlobCsv "
    "asks Azure for a local file path instead of the blob path"
)

DUPLICATE_SHAPE_RESOURCE = (
    "Each add_shape_map() call appends its shape file to report.json's "
    "RegisteredResources, even when the same file is already registered"
)

COLOR_NOT_VALIDATED = "Colour arguments are not validated as hex codes"

MISSING_DATASET_MESSAGE = (
    "shape_map's 'dataset doesn't exist' error is missing its f-string prefix, "
    "so it prints '{dataset_name}' literally"
)


def xfail(reason, condition=True):
    """Return a strict xfail marker for a known bug."""
    return pytest.mark.xfail(condition, reason=f"KNOWN BUG: {reason}", strict=True)
