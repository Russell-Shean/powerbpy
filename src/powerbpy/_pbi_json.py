'''Builders for the JSON pieces that Power BI report files repeat everywhere.

A visual.json is mostly made of a handful of shapes nested inside each
other: a literal value wrapped in ``{"expr": {"Literal": {"Value": ...}}}``,
a colour wrapped in ``{"solid": {"color": ...}}``, a reference to a column
or measure, and lists of ``{"properties": {...}, "selector": {...}}``
entries under ``objects`` and ``visualContainerObjects``. These functions
build those shapes, so a visual class only says what it sets, for example::

    visual.set_object("labels", {"fontSize": literal(12), "color": solid_color("#000000")})

instead of spelling out the nesting by hand.

Values are encoded the way Power BI Desktop writes them:

* ``True`` / ``False``  ->  ``"true"`` / ``"false"``
* a number              ->  ``"12D"`` (a double; pass ``suffix="L"`` for a whole number Desktop stores as ``12L``)
* a string              ->  ``"'text'"`` (quoted, with ``'`` doubled)
'''

from powerbpy._helpers import pbi_literal

# Power BI's QueryAggregateFunction values, used by Aggregation fields.
# "Count" is Desktop's Count menu item, which writes CountNonNull (5), not Count (2):
# recorded in tools/pbipgen/recordings/line_chart step 33. Changed 2027-01-02 (it was 2).
AGGREGATION_FUNCTIONS = {
    "Sum": 0,
    "Avg": 1,
    "Average": 1,
    "Count": 5,
    "Min": 3,
    "Max": 4,
    "CountNonNull": 5,
    "Median": 6,
    "StandardDeviation": 7,
    "Variance": 8,
}

# Power BI's ComparisonKind values, used by Comparison conditions.
EQUAL, GREATER_THAN, GREATER_THAN_OR_EQUAL, LESS_THAN, LESS_THAN_OR_EQUAL = 0, 1, 2, 3, 4


def encode(value, *, suffix="D"):
    '''Encode a Python value as the text of a Power BI ``Literal``.'''
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return f"{value}{suffix}"
    return pbi_literal(value)


def literal_value(value, *, suffix="D"):
    '''``{"Literal": {"Value": ...}}``: a literal inside an expression (conditions, filters).'''
    return {"Literal": {"Value": encode(value, suffix=suffix)}}


def literal(value, *, suffix="D"):
    '''``{"expr": {"Literal": {"Value": ...}}}``: a literal property value.'''
    return {"expr": literal_value(value, suffix=suffix)}


def solid_color(color):
    '''A fixed colour (a hex code such as ``"#3086C3"``) for a colour property.'''
    return {"solid": {"color": literal(color)}}


def theme_color(color_id, percent=0):
    '''A colour from the report theme: ``color_id`` picks the theme colour,
    ``percent`` lightens (positive) or darkens (negative) it.'''
    return {"solid": {"color": {"expr": {"ThemeDataColor": {"ColorId": color_id, "Percent": percent}}}}}


def source_ref(entity):
    '''A reference to a table (``Entity``) of the semantic model.'''
    return {"SourceRef": {"Entity": entity}}


def column(entity, name):
    '''A field that is a column of a table.'''
    return {"Column": {"Expression": source_ref(entity), "Property": name}}


def measure(entity, name):
    '''A field that is a measure of a table.'''
    return {"Measure": {"Expression": source_ref(entity), "Property": name}}


def aggregation(entity, name, function):
    '''A field that aggregates a column; ``function`` is a name from AGGREGATION_FUNCTIONS.'''
    return {"Aggregation": {"Expression": column(entity, name), "Function": AGGREGATION_FUNCTIONS[function]}}


def comparison(kind, left, right):
    '''A ``Comparison`` condition between two expressions (see the ComparisonKind constants).'''
    return {"Comparison": {"ComparisonKind": kind, "Left": left, "Right": right}}


def projection(field, query_ref, native_query_ref, *, active=None):
    '''One field placed in a visual's well (``queryState`` role).'''
    entry = {"field": field, "queryRef": query_ref, "nativeQueryRef": native_query_ref}
    if active is not None:
        entry["active"] = active
    return entry


def column_projection(entity, name, *, active=None):
    '''A column placed in a well, with the queryRef names Desktop gives it.'''
    return projection(column(entity, name), f"{entity}.{name}", name, active=active)


def object_entry(properties, *, selector=None):
    '''One entry of an ``objects`` / ``visualContainerObjects`` list.

    ``properties`` maps property names to values. A value that is already a
    dict or list (built with literal(), solid_color() and so on, or raw JSON
    such as a text box's paragraphs) is used as it is; anything else is
    wrapped with literal().
    '''
    entry = {"properties": {name: value if isinstance(value, (dict, list)) else literal(value)
                            for name, value in properties.items()}}
    if selector is not None:
        entry["selector"] = selector
    return entry


DEFAULT_SELECTOR = {"id": "default"}
