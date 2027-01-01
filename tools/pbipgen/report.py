"""Present a list of changes: a readable list, RFC 6902 patches, an HTML report."""

import html
import json
import os

from tools.pbipgen.diff import ADD, REMOVE


def scrub(text, home=None):
    """Replace the user's home folder with ``~`` (plain, forward-slash and JSON-escaped forms).

    Everything pbipgen writes for committing goes through this, so a local path
    (with the Windows user name) never ends up in the repo.
    """
    home = (home or os.path.expanduser("~")).rstrip("\\/")
    if len(home) < 4:
        return text
    forms = {home, home.replace("\\", "/"), home.replace("/", "\\"),
             json.dumps(home.replace("/", "\\"))[1:-1]}
    for form in sorted(forms, key=len, reverse=True):
        text = text.replace(form, "~")
        text = text.replace(form.lower(), "~")
    return text

_SYMBOL = {ADD: "+", REMOVE: "-"}


def _compact(value, limit=160):
    text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return text if len(text) <= limit else text[:limit] + "..."


def _by_file(changes):
    grouped = {}
    for change in changes:
        grouped.setdefault(change.file, []).append(change)
    return grouped


def change_list(changes, noise=()):
    """Readable text: one line per change, grouped by file."""
    if not changes:
        lines = ["No changes (did Desktop save the file?)."]
    else:
        lines = []
        for file, file_changes in _by_file(changes).items():
            lines.append(file)
            for change in file_changes:
                pointer = change.pointer or "(whole file)"
                if change.op == ADD:
                    lines.append(f"  + {pointer} = {_compact(change.new)}")
                elif change.op == REMOVE:
                    lines.append(f"  - {pointer} (was {_compact(change.old)})")
                else:
                    lines.append(f"  ~ {pointer}: {_compact(change.old)} -> {_compact(change.new)}")
    if noise:
        lines.append(f"({len(noise)} known Desktop noise change(s) hidden)")
    return "\n".join(lines) + "\n"


def json_patches(changes):
    """``{file: [RFC 6902 operations]}``; a whole new or deleted file uses the path ``""``."""
    patches = {}
    for change in changes:
        operation = {"op": change.op, "path": change.pointer}
        if change.op != REMOVE:
            operation["value"] = change.new
        patches.setdefault(change.file, []).append(operation)
    return patches


def html_report(changes, *, title, noise=(), screenshots=()):
    """A standalone HTML page: screenshots (paths relative to the page), then the changes."""
    parts = [
        "<!DOCTYPE html>",
        '<html lang="en"><head><meta charset="utf-8">',
        f"<title>{html.escape(title)}</title>",
        ("<style>body{font-family:system-ui,sans-serif;margin:2rem;max-width:80rem}"
        "table{border-collapse:collapse;width:100%;margin-bottom:1.5rem}"
        "td,th{border:1px solid #ccc;padding:.3rem .5rem;text-align:left;vertical-align:top}"
        "code{white-space:pre-wrap;word-break:break-all}.add{background:#e6ffed}"
        ".remove{background:#ffeef0}.replace{background:#fff8c5}"
        "figure{display:inline-block;margin:0 1rem 1rem 0}img{max-width:38rem;border:1px solid #ccc}"
         "</style></head><body>"),
        f"<h1>{html.escape(title)}</h1>",
        f"<p>{len(changes)} change(s); {len(noise)} known Desktop noise change(s) hidden.</p>",
    ]
    for label, path in screenshots:
        parts.append(f'<figure><img src="{html.escape(path)}" alt="{html.escape(label)}">'
                     f"<figcaption>{html.escape(label)}</figcaption></figure>")
    for file, file_changes in _by_file(changes).items():
        parts.append(f"<h2><code>{html.escape(file)}</code></h2>")
        parts.append("<table><tr><th></th><th>Pointer</th><th>Before</th><th>After</th></tr>")
        for change in file_changes:
            parts.append(
                f'<tr class="{change.op}"><td>{_SYMBOL.get(change.op, "~")}</td>'
                f"<td><code>{html.escape(change.pointer or '(whole file)')}</code></td>"
                f"<td><code>{html.escape(_compact(change.old, 2000)) if change.op != ADD else ''}</code></td>"
                f"<td><code>{html.escape(_compact(change.new, 2000)) if change.op != REMOVE else ''}</code></td></tr>"
            )
        parts.append("</table>")
    parts.append("</body></html>")
    return "\n".join(parts) + "\n"


def write_reports(folder, changes, *, title, noise=(), screenshots=()):
    """Write changes.txt, changes.patch.json and report.html into *folder*."""
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "changes.txt"), "w", encoding="utf-8", newline="\n") as file:
        file.write(scrub(change_list(changes, noise)))
    with open(os.path.join(folder, "changes.patch.json"), "w", encoding="utf-8", newline="\n") as file:
        file.write(scrub(json.dumps(json_patches(changes), indent=2, ensure_ascii=False)) + "\n")
    with open(os.path.join(folder, "report.html"), "w", encoding="utf-8", newline="\n") as file:
        file.write(scrub(html_report(changes, title=title, noise=noise, screenshots=screenshots)))
