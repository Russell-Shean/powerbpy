"""Bugs in powerbpy that the test suite has found but that are not fixed yet.

Tests that hit one of these are marked ``xfail(strict=True)`` with
:func:`xfail`. When the bug is fixed the test starts passing, strict mode turns
that into a failure, and the marker and the entry here must be removed. That
keeps this list honest.

Every bug found so far has been fixed; see BUGS_FOUND_BY_TESTS.md and
CLAUDE_PLAN.md for the history. Add new entries as plain string constants,
for example::

    SOME_BUG = "What goes wrong, and where"
"""

import pandas as pd
import pytest

PANDAS_3 = int(pd.__version__.split(".", 1)[0]) >= 3


def xfail(reason, condition=True):
    """Return a strict xfail marker for a known bug."""
    return pytest.mark.xfail(condition, reason=f"KNOWN BUG: {reason}", strict=True)
