"""Load a .pbip project folder into a dict of parsed files.

Keys are paths relative to the project folder, with forward slashes. Values are:

- JSON files (``.json``, ``.pbir``, ``.pbism``, ``.pbip``, ``.platform``): the
  parsed JSON (a UTF-8 byte-order mark is ignored).
- TMDL files: the tree from :func:`tools.pbipgen.tmdl.parse`.
- Other text files: a list of lines, without line endings.
- Binary files: ``{"binary": True, "size": <bytes>}``.

Desktop's data cache (``.pbi/cache.abf``) and per-user settings
(``.pbi/localSettings.json``, which holds an encrypted, account-specific
signature) are skipped, as Desktop's own .gitignore for PBIP projects does:
they aren't part of the project's definition.
"""

import json
import os

from tools.pbipgen import tmdl

JSON_SUFFIXES = (".json", ".pbir", ".pbism", ".pbip", ".platform")
SKIPPED_FILES = ("cache.abf", "localSettings.json")


def load_file(path):
    """Parse one file (see the module docstring)."""
    with open(path, "rb") as file:
        data = file.read()
    if path.endswith(".tmdl"):
        return tmdl.parse(data.decode("utf-8-sig"))
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return {"binary": True, "size": len(data)}
    if "\x00" in text:
        return {"binary": True, "size": len(data)}
    if path.endswith(JSON_SUFFIXES):
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
    return text.replace("\r\n", "\n").split("\n")


def load_project(root):
    """Return ``{relative path: parsed content}`` for every file under *root*."""
    files = {}
    for folder, dirs, names in os.walk(root):
        dirs.sort()
        for name in sorted(names):
            if name in SKIPPED_FILES:
                continue
            path = os.path.join(folder, name)
            relative = os.path.relpath(path, root).replace(os.sep, "/")
            files[relative] = load_file(path)
    return files


def normalised_text(path):
    """Return a file as stable text: sorted, indented JSON (used by the git diff driver)."""
    content = load_file(path)
    if isinstance(content, list):
        return "\n".join(content) + "\n"
    return json.dumps(content, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
