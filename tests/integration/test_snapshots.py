"""Golden-file tests: generated files must match the stored snapshots.

Any change to what powerbpy writes shows up as a readable diff. When the
change is intended, refresh the snapshots and commit them::

    pytest tests/integration/test_snapshots.py --update-snapshots

Values that change on every run (UUIDs and the temporary folder path) are
replaced with placeholders before comparing. Copied resources (images,
GeoJSON, themes) are compared by a fingerprint of their contents.
"""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison

import difflib
import hashlib
import re
import shutil
from pathlib import Path

import pytest

import known_bugs
from scenarios import SCENARIOS_BY_NAME

SNAPSHOT_DIR = Path(__file__).resolve().parents[1] / "snapshots"
SNAPSHOT_SCENARIOS = ["empty", "full_test_dashboard"]
TEXT_SUFFIXES = {".json", ".tmdl", ".pbip", ".pbir", ".pbism"}
TEXT_NAMES = {".platform", ".gitignore"}  # dotfiles have no suffix in pathlib
UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def normalise(text, root):
    """Replace run-specific values with stable placeholders."""
    root = str(root)
    for form in (root, root.replace("/", "\\"), root.replace("\\", "/")):
        text = text.replace(form, "<ROOT>")
    text = UUID_RE.sub("<UUID>", text)
    return text.replace("\r\n", "\n")


def render_project(project):
    """Return ``{relative_path: normalised_text}`` for every file in a project."""
    project = Path(project)
    root = project.parent
    files = {}
    for path in sorted(project.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(project).as_posix()
        if "StaticResources" in path.parts:
            data = path.read_bytes().replace(b"\r\n", b"\n")
            files[rel] = f"<copied file, sha256 {hashlib.sha256(data).hexdigest()}>\n"
        elif path.suffix in TEXT_SUFFIXES or path.name in TEXT_NAMES:
            files[rel] = normalise(path.read_text(encoding="utf-8-sig"), root)
        else:
            files[rel] = f"<binary file, {path.stat().st_size} bytes>\n"
    return files


def write_snapshot(name, files):
    """Replace the stored snapshot for ``name`` with ``files``."""
    target = SNAPSHOT_DIR / name
    if target.exists():
        shutil.rmtree(target)
    for rel, text in files.items():
        path = target / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


def read_snapshot(name):
    """Load a stored snapshot as ``{relative_path: text}``."""
    target = SNAPSHOT_DIR / name
    return {
        path.relative_to(target).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(target.rglob("*"))
        if path.is_file()
    }


@pytest.mark.parametrize("scenario_name", SNAPSHOT_SCENARIOS)
def test_output_matches_snapshot(scenario_name, built_scenario, request):
    """The generated project must match tests/snapshots/<scenario>."""
    if SCENARIOS_BY_NAME[scenario_name].uses_text_columns and not known_bugs.PANDAS_3:
        pytest.skip("snapshots were recorded with pandas 3, which changes text columns")
    actual = render_project(built_scenario(scenario_name))

    if request.config.getoption("--update-snapshots"):
        write_snapshot(scenario_name, actual)
        pytest.skip(f"snapshot {scenario_name} updated")

    if not (SNAPSHOT_DIR / scenario_name).is_dir():
        pytest.fail(f"No snapshot for {scenario_name}; run pytest --update-snapshots")

    expected = read_snapshot(scenario_name)
    problems = []
    for rel in sorted(set(expected) - set(actual)):
        problems.append(f"missing file: {rel}")
    for rel in sorted(set(actual) - set(expected)):
        problems.append(f"new file: {rel}")
    for rel in sorted(set(actual) & set(expected)):
        if actual[rel] != expected[rel]:
            diff = difflib.unified_diff(
                expected[rel].splitlines(), actual[rel].splitlines(),
                f"snapshot/{rel}", f"generated/{rel}", lineterm="", n=2,
            )
            problems.append("\n".join(list(diff)[:60]))
    assert not problems, (
        "Generated files differ from tests/snapshots. If the change is intended, run "
        "`pytest tests/integration/test_snapshots.py --update-snapshots`.\n\n"
        + "\n\n".join(problems)
    )
