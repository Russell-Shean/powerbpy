"""Parse TMDL (the semantic model's text format) into a normalised tree.

The tree is plain dicts, so it can be diffed like the report's JSON:

- An object line (``table Sales``, ``column 'Start of Year'``, ``ref table X``)
  becomes the key ``"<kind>:<name>"`` with a dict of its contents.
- A property line (``dataType: int64``) becomes ``"dataType": "int64"``.
- A bare word (``legacyRedirects``) becomes ``True``, or a dict if it has
  indented children (``dataAccessOptions``).
- An expression (``measure X = ...``, ``source = ...``) is one string, its
  lines stripped and joined by ``\\n``: under ``"="`` for objects, or as the
  property's value (under ``"="`` when the property also has children, like
  ``linguisticMetadata`` and its ``contentType``). Expression lines are indented
  two levels below their declaration, or fenced with three backticks.
- ``///`` description lines are stored under ``"///"`` of the next object.

Quoting is normalised (``'Sales data'`` and ``Sales data`` give the same key),
because Power BI Desktop removes quotes that powerbpy writes. Line endings and
trailing spaces are ignored.
"""

import re

EXPRESSION_KEY = "="
DESCRIPTION_KEY = "///"
_FENCE = "```"


def unquote(text):
    """Remove TMDL single quotes: ``'Sales data'.Region`` -> ``Sales data.Region``."""
    out = []
    i = 0
    while i < len(text):
        char = text[i]
        if char != "'":
            out.append(char)
            i += 1
            continue
        i += 1
        while i < len(text):
            if text[i] == "'":
                if text[i + 1:i + 2] == "'":
                    out.append("'")
                    i += 2
                    continue
                i += 1
                break
            out.append(text[i])
            i += 1
    return "".join(out)


def _find_outside_quotes(text, targets):
    """Return (index, target) of the first target found outside quotes, or (-1, None)."""
    in_single = in_double = False
    for i, char in enumerate(text):
        if char == "'" and not in_double:
            in_single = not in_single
        elif char == '"' and not in_single:
            in_double = not in_double
        elif not in_single and not in_double:
            for target in targets:
                if text.startswith(target, i):
                    return i, target
    return -1, None


def _depth(line):
    """Indentation depth: tabs, or groups of four spaces."""
    expanded = line.replace("    ", "\t")
    return len(expanded) - len(expanded.lstrip("\t"))


def _split_line(stripped):
    """Split a line into (head, separator, rest); separator is ':', '=' or ''."""
    index, target = _find_outside_quotes(stripped, (":", " =", "="))
    if index < 0:
        return stripped, "", ""
    separator = ":" if target == ":" else "="
    return stripped[:index].strip(), separator, stripped[index + len(target):].strip()


def _normalise_value(value):
    """Normalise a property value: unquote references, keep strings in double quotes."""
    if value.startswith('"'):
        return value
    if re.fullmatch(r"(?:'(?:[^']|'')*'|[^\s'.]+)(?:\.(?:'(?:[^']|'')*'|[^\s'.]+))*", value):
        return unquote(value)
    return value


def _add(container, key, value):
    """Add a key, numbering duplicates (``key#2``) so nothing is lost."""
    if key not in container:
        container[key] = value
        return
    number = 2
    while f"{key}#{number}" in container:
        number += 1
    container[f"{key}#{number}"] = value


def _read_fence(lines, i, rest, _depth_unused):
    """Read a fenced expression; return (text, index of the next line)."""
    body = [rest[3:]] if rest[3:].strip() else []
    while i < len(lines):
        line = lines[i].strip()
        i += 1
        if line.endswith(_FENCE):
            if line[:-3].rstrip():
                body.append(line[:-3].rstrip())
            break
        body.append(line)
    return "\n".join(body), i


def _read_indented(lines, i, rest, depth):
    """Read an expression indented two levels below its declaration."""
    body = [rest] if rest else []
    while i < len(lines):
        line = lines[i].rstrip()
        if line.strip():
            if _depth(line) < depth + 2:
                break
            body.append(line.strip())
        i += 1
    return "\n".join(body), i


def parse(text):
    """Parse TMDL text into a nested dict (see the module docstring)."""
    # pylint: disable=too-many-branches, too-many-locals, too-many-statements
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    root = {}
    stack = [(-1, root)]  # (depth, container)
    description = []
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        i += 1
        stripped = line.strip()
        if not stripped:
            continue
        depth = _depth(line)
        if stripped.startswith(DESCRIPTION_KEY):
            description.append(stripped[3:].strip())
            continue

        while stack and stack[-1][0] >= depth:
            stack.pop()
        parent = stack[-1][1]

        head, separator, rest = _split_line(stripped)
        tokens = head.split(None, 1)
        is_object = separator != ":" and len(tokens) == 2
        if separator == ":" and " " in head.strip() and not head.startswith("'"):
            # "ref table X" never has a colon; a space before ':' means the colon
            # is part of a name, e.g. column 'a: b' was unquoted by Desktop.
            is_object = True
            tokens = stripped.split(None, 1)
            separator, rest = "", ""

        expression = None
        if separator == "=":
            reader = _read_fence if rest.startswith(_FENCE) else _read_indented
            expression, i = reader(lines, i, rest, depth)

        if is_object:
            kind, name = tokens[0], unquote(tokens[1].strip())
            node = {}
            if description:
                node[DESCRIPTION_KEY] = "\n".join(description)
            if expression is not None:
                node[EXPRESSION_KEY] = expression
            _add(parent, f"{kind}:{name}", node)
            stack.append((depth, node))
        elif separator == ":":
            _add(parent, unquote(head), _normalise_value(rest))
        elif separator == "=":
            # May have children too (linguisticMetadata has contentType).
            node = {EXPRESSION_KEY: expression}
            _add(parent, unquote(head), node)
            stack.append((depth, node))
        else:
            node = {}
            _add(parent, unquote(head), node)
            stack.append((depth, node))
        description = []

    return _flags_to_true(root)


def _flags_to_true(node):
    """Bare words with no children become True; a property that is only an expression becomes its text."""
    for key, value in list(node.items()):
        if isinstance(value, dict):
            if not value:
                node[key] = True
            elif ":" not in key and list(value) == [EXPRESSION_KEY]:
                node[key] = value[EXPRESSION_KEY]
            else:
                node[key] = _flags_to_true(value)
    return node
