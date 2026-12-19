'''Internal helpers for quoting names and text and for validating arguments.'''

import re
import warnings

_HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}(?:[0-9A-Fa-f]{2})?$")


def pbi_literal(text):
    """Return ``text`` as a Power BI report literal: ``'text'`` with ``'`` doubled."""
    return "'" + str(text).replace("'", "''") + "'"


_PLAIN_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def tmdl_name(name, *, always=False):
    """Return a TMDL object name, quoted (with ``'`` doubled) when it needs it.

    Simple names (letters, digits, underscores) are left as they are, as
    Power BI Desktop writes them. ``always=True`` quotes every name.
    """
    name = str(name)
    if not always and _PLAIN_NAME.match(name):
        return name
    return "'" + name.replace("'", "''") + "'"


def unquote_tmdl_name(name):
    """Turn a TMDL object name into plain text (``'a b'`` -> ``a b``)."""
    name = name.strip()
    if len(name) >= 2 and name[0] == "'" and name[-1] == "'":
        return name[1:-1].replace("''", "'")
    return name


def dax_table(name):
    """Return a table reference for DAX (``'my table'``)."""
    return "'" + str(name).replace("'", "''") + "'"


def dax_column(table, column):
    """Return a column reference for DAX (``'my table'[my column]``)."""
    return f"{dax_table(table)}[{str(column).replace(']', ']]')}]"


def m_string(text):
    """Return ``text`` as a Power Query (M) string literal with ``"`` doubled."""
    return '"' + str(text).replace('"', '""') + '"'


def check_int(name, value, *, allow_none=True):
    """Raise ValueError unless ``value`` is an int (``bool`` is not accepted)."""
    if value is None and allow_none:
        return
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(  # noqa: TRY004 - ValueError kept for backwards compatibility
            f"Sorry! The {name} argument must be an integer, not {value!r}. "
            "Please confirm you didn't put quotes around a number"
        )


def check_percent(name, value, *, minimum=0, maximum=100):
    """Raise ValueError unless ``value`` is an int between ``minimum`` and ``maximum``."""
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an integer between {minimum} and {maximum}, not {value!r}")


def check_color(name, value):
    """Raise ValueError unless ``value`` is ``None`` or a ``#RRGGBB``/``#RRGGBBAA`` hex code."""
    if value is None:
        return
    if not isinstance(value, str) or not _HEX_COLOR.match(value):
        raise ValueError(f"{name} must be a hex colour such as '#3086C3', not {value!r}")


def check_colors(name, values):
    """Check every colour in a list."""
    for i, value in enumerate(values):
        check_color(f"{name}[{i}]", value)


# Python encoding name -> Windows code page used by Power Query's Csv.Document
_CODE_PAGES = {
    "utf_8": 65001,
    "utf_8_sig": 65001,
    "cp1252": 1252,
    "latin_1": 28591,
    "iso8859_15": 28605,
    "utf_16": 1200,
    "utf_16_le": 1200,
    "utf_16_be": 1201,
    "ascii": 20127,
}


def code_page(encoding):
    """Return the Windows code page Power Query needs for a Python encoding name."""
    import codecs  # pylint: disable=import-outside-toplevel
    try:
        name = codecs.lookup(encoding).name.replace("-", "_")
    except LookupError as error:
        raise ValueError(f"Unknown encoding {encoding!r}") from error
    if name not in _CODE_PAGES:
        raise ValueError(
            f"powerbpy can't tell Power BI about the {encoding!r} encoding yet. "
            f"Supported: {', '.join(sorted(_CODE_PAGES))}"
        )
    return _CODE_PAGES[name]


def renamed_argument(old_name, old_value, new_name, new_value, *, new_default=None):
    """Support an argument's old name: return the value to use and warn if the old name was used.

    ``new_default`` is the new argument's default, so passing only the old
    name is not mistaken for passing both.
    """
    if old_value is None:
        return new_value
    if new_value is not None and new_value != new_default:
        raise TypeError(f"Pass {new_name} or {old_name}, not both ({old_name} is its old name)")
    warnings.warn(f"{old_name} is deprecated; use {new_name}", DeprecationWarning, stacklevel=3)
    return old_value
