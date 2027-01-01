"""Learn Power BI Desktop's "noise" from no-op saves, and filter it out of diffs.

A no-op save opens a project in Desktop and saves it without changing anything.
Whatever changes is noise: Desktop's own rewriting (TMDL quoting,
compatibilityLevel, renumbered tab order, new settings files, ...).

Each difference becomes a pattern: the file path and JSON pointer with the
parts that vary between projects replaced by ``*`` (page and visual folder
names, list positions, table/column/measure names, lineage tags). The patterns
are kept in a running list, ``noise/learned.json``, with how often each was seen,
an example and the recordings it came from; ``noise/LEARNED.md`` is generated
from it. Later the list will become an editable rules file (Part 6 of
CLAUDE_PLAN.md).
"""

import datetime
import fnmatch
import json
import os
import re

from tools.pbipgen.report import scrub

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PATH = os.path.join(HERE, "noise", "learned.json")

# Folder names chosen by the author, and TMDL objects named after the data.
_FOLDER_AFTER = ("pages", "visuals", "bookmarks", "tables", "cultures", "roles", "perspectives")
_NAMED_KINDS = ("table", "column", "measure", "hierarchy", "level", "partition",
                "relationship", "calculationItem", "ref")


def generalise(file, pointer):
    """Return the pattern ``file#pointer`` with varying parts replaced by ``*``."""
    parts = file.split("/")
    for index, part in enumerate(parts[:-1]):
        if part in _FOLDER_AFTER and index + 1 < len(parts) - 1:
            parts[index + 1] = "*"
    if file.endswith(".tmdl") and len(parts) > 1 and parts[-2] in _FOLDER_AFTER:
        parts[-1] = "*.tmdl"
    if parts[0].endswith((".Report", ".SemanticModel")):
        parts[0] = "*" + parts[0][parts[0].rindex("."):]
    elif parts[0].endswith(".pbip"):
        parts[0] = "*.pbip"

    tokens = pointer.split("/")
    for index, token in enumerate(tokens):
        if token.isdigit():
            tokens[index] = "*"
        elif ":" in token and token.split(":", 1)[0] in _NAMED_KINDS:
            tokens[index] = token.split(":", 1)[0] + ":*"
    return "/".join(parts) + "#" + "/".join(tokens)


def _pattern_regex(pattern):
    # fnmatch's [] ranges must not apply to pointers; escape them.
    return re.compile(fnmatch.translate(pattern.replace("[", "[[]")))


class NoiseList:
    """The running list of learned noise patterns."""

    def __init__(self, path=None):
        self.path = path = path or DEFAULT_PATH
        self.entries = {}
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as file:
                for entry in json.load(file):
                    self.entries[entry["pattern"]] = entry
        self._compiled = {}

    def learn(self, changes, source):
        """Add every change from a no-op save; return the patterns that were new."""
        today = datetime.date.today().isoformat()
        new_patterns = []
        for change in changes:
            pattern = generalise(change.file, change.pointer)
            entry = self.entries.get(pattern)
            if entry is None:
                entry = self.entries[pattern] = {
                    "pattern": pattern,
                    "ops": [],
                    "seen": 0,
                    "first_seen": today,
                    "sources": [],
                    "example": {"location": change.location,
                                "old": _short(change.old), "new": _short(change.new)},
                }
                new_patterns.append(pattern)
            entry["seen"] += 1
            entry["last_seen"] = today
            if change.op not in entry["ops"]:
                entry["ops"] = sorted(entry["ops"] + [change.op])
            if source not in entry["sources"]:
                entry["sources"].append(source)
        self._compiled = {}
        return new_patterns

    def match(self, change):
        """Return the pattern that marks *change* as noise, or None."""
        location = change.location
        for pattern, entry in self.entries.items():
            if change.op not in entry["ops"]:
                continue
            regex = self._compiled.get(pattern)
            if regex is None:
                regex = self._compiled[pattern] = _pattern_regex(pattern)
            if regex.match(location):
                return pattern
        return None

    def split(self, changes):
        """Return (real changes, noise changes)."""
        real, noise = [], []
        for change in changes:
            (noise if self.match(change) else real).append(change)
        return real, noise

    def save(self):
        """Write learned.json and the generated LEARNED.md next to it."""
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        entries = [self.entries[key] for key in sorted(self.entries)]
        with open(self.path, "w", encoding="utf-8", newline="\n") as file:
            file.write(scrub(json.dumps(entries, indent=2, ensure_ascii=False)) + "\n")
        with open(os.path.join(os.path.dirname(self.path), "LEARNED.md"), "w",
                  encoding="utf-8", newline="\n") as file:
            file.write(scrub(self.markdown()))

    def markdown(self):
        """The running list as a Markdown table."""
        lines = [
            "# Power BI Desktop noise learned from no-op saves",
            "",
            "Generated by `python -m tools.pbipgen` from `learned.json`; don't edit by hand.",
            "",
            "| Pattern | Ops | Seen | First seen | Example (old -> new) |",
            "|---|---|---|---|---|",
        ]
        for key in sorted(self.entries):
            entry = self.entries[key]
            example = entry["example"]
            lines.append(
                f"| `{key}` | {', '.join(entry['ops'])} | {entry['seen']} | {entry['first_seen']} "
                f"| `{_cell(example['old'])}` -> `{_cell(example['new'])}` |"
            )
        return "\n".join(lines) + "\n"


def _short(value, limit=200):
    text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return text if len(text) <= limit else text[:limit] + "..."


def _cell(text):
    return str(text).replace("|", "\\|").replace("`", "'")[:80]
