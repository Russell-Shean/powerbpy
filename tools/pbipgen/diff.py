"""Structural diff of two loaded projects (see :mod:`tools.pbipgen.project`).

Differences are reported per value, with JSON pointers (RFC 6901), so key order,
indentation and line endings never show up. Lists are compared item by item.
"""

import copy
from dataclasses import dataclass, field

ADD, REMOVE, REPLACE = "add", "remove", "replace"
_MISSING = object()


def escape(token):
    """Escape one JSON pointer token (RFC 6901)."""
    return str(token).replace("~", "~0").replace("/", "~1")


@dataclass
class Change:
    """One difference: *op* on *pointer* inside *file*."""

    file: str
    pointer: str
    op: str
    old: object = None
    new: object = None
    tags: list = field(default_factory=list)

    @property
    def location(self):
        """``file#pointer``: what noise patterns are matched against."""
        return f"{self.file}#{self.pointer}"


def diff_values(old, new, file="", pointer=""):
    """Yield the changes that turn *old* into *new*."""
    if isinstance(old, dict) and isinstance(new, dict):
        for key in sorted(set(old) | set(new), key=str):
            child = f"{pointer}/{escape(key)}"
            yield from _diff_child(old.get(key, _MISSING), new.get(key, _MISSING), file, child)
    elif isinstance(old, list) and isinstance(new, list):
        for index in range(max(len(old), len(new))):
            if index >= len(new):
                break
            left = old[index] if index < len(old) else _MISSING
            yield from _diff_child(left, new[index], file, f"{pointer}/{index}")
        # Items removed from the end, last first, so the patch applies in order.
        for index in range(len(old) - 1, len(new) - 1, -1):
            yield Change(file, f"{pointer}/{index}", REMOVE, old[index], None)
    elif old != new or type(old) is not type(new):
        yield Change(file, pointer, REPLACE, old, new)


def _diff_child(old, new, file, pointer):
    if old is _MISSING:
        yield Change(file, pointer, ADD, None, new)
    elif new is _MISSING:
        yield Change(file, pointer, REMOVE, old, None)
    else:
        yield from diff_values(old, new, file, pointer)


def diff_projects(old, new):
    """Return the list of changes between two loaded projects."""
    changes = []
    for file in sorted(set(old) | set(new)):
        if file not in old:
            changes.append(Change(file, "", ADD, None, new[file]))
        elif file not in new:
            changes.append(Change(file, "", REMOVE, old[file], None))
        else:
            changes.extend(diff_values(old[file], new[file], file))
    return changes


def _unescape(token):
    return token.replace("~1", "/").replace("~0", "~")


def apply_patch(document, operations):
    """Apply RFC 6902 add / remove / replace operations (as written by
    :func:`tools.pbipgen.report.json_patches`) and return the new document."""
    document = copy.deepcopy(document)
    for operation in operations:
        if operation["path"] == "":
            document = None if operation["op"] == REMOVE else copy.deepcopy(operation["value"])
            continue
        *parents, last = [_unescape(token) for token in operation["path"].split("/")[1:]]
        target = document
        for token in parents:
            target = target[int(token)] if isinstance(target, list) else target[token]
        if isinstance(target, list):
            index = int(last)
            if operation["op"] == REMOVE:
                del target[index]
            elif operation["op"] == ADD:
                target.insert(index, copy.deepcopy(operation["value"]))
            else:
                target[index] = copy.deepcopy(operation["value"])
        elif operation["op"] == REMOVE:
            del target[last]
        else:
            target[last] = copy.deepcopy(operation["value"])
    return document
