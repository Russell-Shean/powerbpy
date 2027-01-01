"""Tests for the pbipgen developer tool (tools/pbipgen)."""

# pylint: disable=missing-function-docstring, missing-class-docstring, use-implicit-booleaness-not-comparison, unused-argument, too-few-public-methods

import json
import os
import subprocess

import pytest

from tools.pbipgen import cli, noise, recorder, tmdl
from tools.pbipgen import report as report_module
from tools.pbipgen.diff import (
    ADD,
    REMOVE,
    REPLACE,
    Change,
    apply_patch,
    diff_projects,
    diff_values,
)
from tools.pbipgen.project import load_file, load_project, normalised_text
from tools.pbipgen.recorder import noop_save as real_noop_save
from tools.pbipgen.recorder import wait_for_desktop as real_wait_for_desktop
from tools.pbipgen.report import change_list, html_report, json_patches, write_reports

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def no_real_desktop(monkeypatch, tmp_path):
    """Fail instead of launching Power BI Desktop, and never touch the real noise list."""
    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to launch Power BI Desktop")
    monkeypatch.setattr(recorder, "noop_save", refuse)
    monkeypatch.setattr(recorder, "wait_for_desktop", refuse)
    monkeypatch.setattr(noise, "DEFAULT_PATH", str(tmp_path / "default_noise" / "learned.json"))


# --- TMDL -------------------------------------------------------------------

def test_tmdl_quoting_is_normalised():
    quoted = "table 'Sales data'\n\tcolumn 'Region'\n\t\tsortByColumn: 'Region order'\n"
    unquoted = "table 'Sales data'\n\tcolumn Region\n\t\tsortByColumn: 'Region order'\n"
    assert tmdl.parse(quoted) == tmdl.parse(unquoted)
    assert tmdl.parse(quoted) == {"table:Sales data": {"column:Region": {"sortByColumn": "Region order"}}}
    assert tmdl.unquote("'it''s'.x") == "it's.x"


def test_tmdl_expressions_properties_and_flags():
    text = (
        "/// Total sales\n"
        "measure Total =\r\n"
        "\t\tSUM('Sales data'[x])\r\n"
        "\tformatString: \"#,0\"\r\n"
        "\r\n"
        "partition p = m\n"
        "\tmode: import\n"
        "\tsource =\n"
        "\t\t\tlet\n"
        "\t\t\t    a = 1\n"
        "\t\t\tin a\n"
        "model Model\n"
        "\tdataAccessOptions\n"
        "\t\tlegacyRedirects\n"
        "\tannotation X = 1\n"
        "\tannotation X = 2\n"
        "cultureInfo en-US\n"
        "\tlinguisticMetadata = ```\n"
        "\t\t{\"a\": 1}\n"
        "\t\t```\n"
        "\t\tcontentType: json\n"
    )
    tree = tmdl.parse(text)
    assert tree["measure:Total"] == {"///": "Total sales", "=": "SUM('Sales data'[x])", "formatString": '"#,0"'}
    assert tree["partition:p"] == {"=": "m", "mode": "import", "source": "let\na = 1\nin a"}
    assert tree["model:Model"]["dataAccessOptions"] == {"legacyRedirects": True}
    assert tree["model:Model"]["annotation:X"] == {"=": "1"}
    assert tree["model:Model"]["annotation:X#2"] == {"=": "2"}
    assert tree["cultureInfo:en-US"]["linguisticMetadata"] == {"=": '{"a": 1}', "contentType": "json"}


def test_tmdl_four_space_indentation_and_ref_lines():
    tree = tmdl.parse("model Model\n    culture: en-US\nref table 'Sales data'\n")
    assert tree == {"model:Model": {"culture": "en-US"}, "ref:table Sales data": True}


# --- Projects and diffs ----------------------------------------------------

def _write(path, content, mode="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if mode == "wb":
        with open(path, mode) as file:  # pylint: disable=unspecified-encoding
            file.write(content)
    else:
        with open(path, mode, encoding="utf-8", newline="") as file:
            file.write(content)


def test_load_project_parses_each_kind(tmp_path):
    _write(tmp_path / "a.Report" / "visual.json", '﻿{"b": 1, "a": [1, 2]}')
    _write(tmp_path / "a.Report" / "bad.json", "{not json")
    _write(tmp_path / "a.SemanticModel" / "definition" / "model.tmdl", "model Model\n\tculture: en-US\n")
    _write(tmp_path / "a.SemanticModel" / ".pbi" / "cache.abf", b"\x00\x01", "wb")
    _write(tmp_path / "a.SemanticModel" / ".pbi" / "localSettings.json", '{"securityBindingsSignature": "x"}')
    _write(tmp_path / "image.png", b"\x89PNG\x00\xff\xfe", "wb")
    _write(tmp_path / ".gitignore", "x\r\ny\r\n")
    files = load_project(tmp_path)
    assert files["a.Report/visual.json"] == {"b": 1, "a": [1, 2]}
    assert files["a.Report/bad.json"] == ["{not json"]
    assert files["a.SemanticModel/definition/model.tmdl"] == {"model:Model": {"culture": "en-US"}}
    assert files["image.png"] == {"binary": True, "size": 7}
    assert files[".gitignore"] == ["x", "y", ""]
    assert "a.SemanticModel/.pbi/cache.abf" not in files
    assert "a.SemanticModel/.pbi/localSettings.json" not in files
    assert load_file(str(tmp_path / "a.SemanticModel" / ".pbi" / "cache.abf")) == {"binary": True, "size": 2}
    assert normalised_text(str(tmp_path / "a.Report" / "visual.json")) == '{\n  "a": [\n    1,\n    2\n  ],\n  "b": 1\n}\n'
    assert normalised_text(str(tmp_path / ".gitignore")) == "x\ny\n\n"


def test_diff_values_reports_each_kind_of_change():
    old = {"same": 1, "gone": 2, "changed": "a", "list": [1, 2, 3], "flag": True, "a/b": 0}
    new = {"same": 1, "added": 3, "changed": "b", "list": [1, 9], "flag": 1, "a/b": 1}
    changes = {(c.pointer, c.op): (c.old, c.new) for c in diff_values(old, new, "f")}
    assert changes == {
        ("/a~1b", REPLACE): (0, 1),
        ("/added", ADD): (None, 3),
        ("/changed", REPLACE): ("a", "b"),
        ("/flag", REPLACE): (True, 1),
        ("/gone", REMOVE): (2, None),
        ("/list/1", REPLACE): (2, 9),
        ("/list/2", REMOVE): (3, None),
    }


def test_diff_projects_whole_files():
    changes = diff_projects({"old.json": {}, "both.json": {"a": 1}}, {"new.json": {}, "both.json": {"a": 1}})
    assert [(c.file, c.pointer, c.op) for c in changes] == [("new.json", "", ADD), ("old.json", "", REMOVE)]
    assert changes[0].location == "new.json#"


# --- Noise -----------------------------------------------------------------

def test_generalise_replaces_author_and_data_names():
    assert noise.generalise("demo.Report/definition/pages/p1/visuals/v9/visual.json",
                            "/visual/objects/legend/0/properties/show") == \
        "*.Report/definition/pages/*/visuals/*/visual.json#/visual/objects/legend/*/properties/show"
    assert noise.generalise("demo.SemanticModel/definition/tables/Sales.tmdl",
                            "/table:Sales/column:Region/lineageTag") == \
        "*.SemanticModel/definition/tables/*.tmdl#/table:*/column:*/lineageTag"
    assert noise.generalise("demo.pbip", "/version") == "*.pbip#/version"
    assert noise.generalise(".gitignore", "/annotation:X") == ".gitignore#/annotation:X"


def test_noise_list_learns_matches_and_saves(tmp_path):
    path = tmp_path / "noise" / "learned.json"
    learned = noise.NoiseList(str(path))
    noop = [Change("a.SemanticModel/definition/database.tmdl", "/database/compatibilityLevel", REPLACE, "1567", "1606"),
            Change("a.Report/definition/pages/p1/visuals/v1/visual.json", "/visual/[x]", ADD, None, 1)]
    assert len(learned.learn(noop, "feature/01-noop")) == 2
    assert learned.learn(noop[:1], "other/01-noop") == []
    learned.save()

    reloaded = noise.NoiseList(str(path))
    entry = reloaded.entries["*.SemanticModel/definition/database.tmdl#/database/compatibilityLevel"]
    assert entry["seen"] == 2
    assert entry["sources"] == ["feature/01-noop", "other/01-noop"]
    assert entry["ops"] == [REPLACE]
    assert "| `*.SemanticModel" in (tmp_path / "noise" / "LEARNED.md").read_text(encoding="utf-8")

    later = [Change("b.SemanticModel/definition/database.tmdl", "/database/compatibilityLevel", REPLACE, "1", "2"),
             Change("b.SemanticModel/definition/database.tmdl", "/database/compatibilityLevel", REMOVE, "1", None),
             Change("b.Report/definition/pages/p2/visuals/v7/visual.json", "/visual/[x]", ADD, None, 2),
             Change("b.Report/definition/pages/p2/visuals/v7/visual.json", "/visual/y", ADD, None, 2)]
    real, hidden = reloaded.split(later)
    assert [c.op for c in hidden] == [REPLACE, ADD]
    assert [c.pointer for c in real] == ["/database/compatibilityLevel", "/visual/y"]


# --- Reports ---------------------------------------------------------------

CHANGES = [Change("v.json", "/a", ADD, None, {"x": 1}),
           Change("v.json", "/b", REMOVE, 2, None),
           Change("v.json", "/c", REPLACE, "<old>", "new"),
           Change("new.json", "", ADD, None, {})]


def test_change_list_and_patches():
    text = change_list(CHANGES, noise=[CHANGES[0]])
    assert "v.json\n  + /a = {\"x\": 1}\n  - /b (was 2)\n  ~ /c: \"<old>\" -> \"new\"\n" in text
    assert "  + (whole file) = {}" in text
    assert "(1 known Desktop noise change(s) hidden)" in text
    assert change_list([]).startswith("No changes")
    assert json_patches(CHANGES) == {
        "v.json": [{"op": "add", "path": "/a", "value": {"x": 1}},
                   {"op": "remove", "path": "/b"},
                   {"op": "replace", "path": "/c", "value": "new"}],
        "new.json": [{"op": "add", "path": "", "value": {}}],
    }


def test_html_report_escapes_and_write_reports(tmp_path):
    page = html_report(CHANGES, title="a <b>", screenshots=[("after", "shot.png")])
    assert "<title>a &lt;b&gt;</title>" in page
    assert "&quot;&lt;old&gt;&quot;" in page
    assert '<img src="shot.png" alt="after">' in page
    write_reports(str(tmp_path), CHANGES, title="t")
    assert sorted(os.listdir(tmp_path)) == ["changes.patch.json", "changes.txt", "report.html"]
    assert json.loads((tmp_path / "changes.patch.json").read_text(encoding="utf-8"))["v.json"][0]["op"] == "add"


# --- Recorder --------------------------------------------------------------

def _baseline(path):
    _write(os.path.join(path, "baseline.pbip"), "{}")
    _write(os.path.join(path, "baseline.SemanticModel", "definition", "database.tmdl"),
           "database\n\tcompatibilityLevel: 1567\n")
    _write(os.path.join(path, "baseline.Report", "definition", "pages", "p1", "visuals", "v1", "visual.json"),
           json.dumps({"visual": {"visualType": "lineChart"}}))


def _desktop_edit(edits):
    """A fake Desktop that applies {relative path: content} edits to the project."""
    def open_desktop(pbip):
        root = os.path.dirname(pbip)
        for relative, content in edits.items():
            _write(os.path.join(root, relative), content)
        _write(os.path.join(root, "baseline.SemanticModel", ".pbi", "cache.abf"), b"\x00", "wb")
    return open_desktop


VISUAL = "baseline.Report/definition/pages/p1/visuals/v1/visual.json"
DATABASE = "baseline.SemanticModel/definition/database.tmdl"


def test_recording_noop_then_change(tmp_path, capsys):
    session = recorder.Recording("line_chart", root=str(tmp_path))
    with pytest.raises(RuntimeError):
        session.record("noop", noop_desktop=_desktop_edit({}))
    session.new(build=_baseline, auto_noop=False)
    with pytest.raises(FileExistsError):
        session.new(build=_baseline)

    learned = noise.NoiseList(str(tmp_path / "learned.json"))
    step, real, hidden = session.record("noop", noop_desktop=_desktop_edit(
        {DATABASE: "database\n\tcompatibilityLevel: 1606\n"}), noise_list=learned)
    assert (step["folder"], step["kind"], step["learned_patterns"]) == ("01-noop", "noop", 1)
    assert real == [] and len(hidden) == 1
    assert not os.path.exists(tmp_path / "line_chart" / "01-noop" / "project" / "baseline.SemanticModel" / ".pbi" / "cache.abf")

    shot = tmp_path / "shot.png"
    shot.write_bytes(b"png")
    step, real, hidden = session.record(
        "legend-top", note="Legend on, top", noise_list=learned, screenshot=str(shot), auto_noop=False,
        open_desktop=_desktop_edit({
            DATABASE: "database\n\tcompatibilityLevel: 1601\n",
            VISUAL: json.dumps({"visual": {"visualType": "lineChart", "objects": {"legend": [{"show": True}]}}}),
        }))
    assert [(c.pointer, c.op) for c in real] == [("/visual/objects", ADD)]
    assert len(hidden) == 1
    folder = tmp_path / "line_chart" / "02-legend-top"
    assert "+ /visual/objects" in (folder / "changes.txt").read_text(encoding="utf-8")
    assert "screenshot.png" in (folder / "report.html").read_text(encoding="utf-8")
    assert (folder / "screenshot.png").exists()
    saved = json.loads((tmp_path / "line_chart" / "session.json").read_text(encoding="utf-8"))
    assert [s["folder"] for s in saved["steps"]] == ["00-baseline", "01-noop", "02-legend-top"]
    assert saved["steps"][2]["note"] == "Legend on, top"
    assert "+ /visual/objects" in session.summary(real, hidden)
    assert recorder.Recording("line_chart", root=str(tmp_path)).steps == saved["steps"]
    assert capsys.readouterr().err == ""


def test_recording_warns_without_noop(tmp_path, capsys):
    session = recorder.Recording("x", root=str(tmp_path))
    session.new(build=_baseline, auto_noop=False)
    session.record("change", open_desktop=_desktop_edit({}), noise_list=noise.NoiseList(str(tmp_path / "n.json")),
                   auto_noop=False)
    assert "no no-op save yet" in capsys.readouterr().err


def test_default_baseline_is_built_with_powerbpy(tmp_path):
    dashboard = recorder.build_default_baseline(str(tmp_path / "baseline"))
    assert len(dashboard.pages) == 1
    assert os.path.exists(tmp_path / "baseline" / "baseline.pbip")


def test_wait_for_desktop_waits_for_the_process(monkeypatch):
    states = iter([False, True, True, False])
    launched = []

    class FakePopen:  # pylint: disable=too-few-public-methods
        def __init__(self, args):
            launched.append(args)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr("powerbpy.dashboard._find_power_bi_desktop", lambda path: "PBIDesktop.exe")
    monkeypatch.setattr(recorder.subprocess, "Popen", FakePopen)
    monkeypatch.setattr(recorder, "_desktop_running", lambda: next(states))
    real_wait_for_desktop("a.pbip", poll=0)
    assert launched[0][0] == "PBIDesktop.exe" and launched[0][1].endswith("a.pbip")

    monkeypatch.setattr(recorder, "_desktop_running", lambda: False)
    with pytest.raises(TimeoutError):
        real_wait_for_desktop("a.pbip", poll=0, start_timeout=-1)


def test_desktop_running_reads_tasklist(monkeypatch):
    class Result:  # pylint: disable=too-few-public-methods
        stdout = "PBIDesktop.exe   1234 Console"

    monkeypatch.setattr(recorder.subprocess, "run", lambda *a, **k: Result())
    assert recorder._desktop_running()  # pylint: disable=protected-access


# --- Command line ----------------------------------------------------------

def test_cli_diff_learn_and_textconv(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(noise, "DEFAULT_PATH", str(tmp_path / "noise" / "learned.json"))
    old, new = tmp_path / "old", tmp_path / "new"
    _write(old / "v.json", '{"a": 1, "b": 1}')
    _write(new / "v.json", '{"a": 2, "b": 2}')
    _write(new / "noop.json", '{"a": 2}')

    _write(tmp_path / "noop" / "v.json", '{"a": 1, "b": 5}')
    assert cli.main(["learn-noise", str(old), str(tmp_path / "noop"), "--source", "t"]) == 0
    assert "1 new noise pattern(s)" in capsys.readouterr().out

    assert cli.main(["diff", str(old), str(new), "--out", str(tmp_path / "out")]) == 0
    out = capsys.readouterr().out
    assert "~ /a: 1 -> 2" in out and "/b" not in out and "1 known Desktop noise" in out
    assert (tmp_path / "out" / "report.html").exists()
    assert cli.main(["diff", str(old), str(new), "--all"]) == 0
    assert "~ /b: 1 -> 2" in capsys.readouterr().out

    assert cli.main(["textconv", str(new / "v.json")]) == 0
    assert capsys.readouterr().out == '{\n  "a": 2,\n  "b": 2\n}\n'


def test_cli_install_diff_driver(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(cli.subprocess, "run", lambda args, check: calls.append(args))
    assert cli.main(["install-diff-driver"]) == 0
    assert calls[0][:3] == ["git", "config", "diff.pbir.textconv"]
    assert calls[0][3].endswith("-m tools.pbipgen textconv")
    assert "diff.pbir.textconv" in capsys.readouterr().out


def test_cli_record(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(recorder, "RECORDINGS", str(tmp_path))
    monkeypatch.setattr(recorder, "build_default_baseline", _baseline)
    noops = iter([{DATABASE: "database\n\tcompatibilityLevel: 1606\n"}, {}, {}])

    def fake_noop(pbip, desktop=None):
        _desktop_edit(next(noops))(pbip)
        return "WROTE 1 file(s)"

    monkeypatch.setattr(recorder, "noop_save", fake_noop)
    monkeypatch.setattr(recorder, "wait_for_desktop", lambda pbip, desktop=None: _desktop_edit(
        {VISUAL: json.dumps({"visual": {"visualType": "lineChart", "title": "T"}})})(pbip))

    assert cli.main(["record", "f", "new"]) == 0
    assert cli.main(["record", "f", "title", "--note", "a title"]) == 0
    assert cli.main(["record", "f", "noop"]) == 0
    out = capsys.readouterr().out
    assert "Baseline saved" in out
    assert "No-op save 01-noop: WROTE 1 file(s); 1 change(s), 1 new noise pattern(s)" in out
    assert "No-op save 02-noop: WROTE 1 file(s); 0 change(s)" in out
    assert "Make the change 'title'" in out and "+ /visual/title" in out
    assert "03-title/report.html" in out.replace(os.sep, "/")
    assert "No-op save 04-noop" in out
    steps = json.loads((tmp_path / "f" / "session.json").read_text(encoding="utf-8"))["steps"]
    assert [(s["folder"], s["note"]) for s in steps] == [
        ("00-baseline", "powerbpy baseline"), ("01-noop", "automatic no-op save"),
        ("02-noop", "automatic no-op save"), ("03-title", "a title"), ("04-noop", "")]
    assert steps[1]["desktop"] == "WROTE 1 file(s)"


def test_cli_record_without_noop(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(recorder, "RECORDINGS", str(tmp_path))
    monkeypatch.setattr(recorder, "build_default_baseline", _baseline)
    monkeypatch.setattr(recorder, "wait_for_desktop", lambda pbip, desktop=None: None)
    assert cli.main(["record", "f", "new", "--no-noop"]) == 0
    assert cli.main(["record", "f", "x", "--no-noop"]) == 0
    assert "No changes" in capsys.readouterr().out


def test_noop_save_runs_the_script(monkeypatch):
    calls = []

    class Result:
        def __init__(self, returncode, stdout, stderr=""):
            self.returncode, self.stdout, self.stderr = returncode, stdout, stderr

    monkeypatch.setattr("powerbpy.dashboard._find_power_bi_desktop", lambda path: "PBIDesktop.exe")
    monkeypatch.setattr(recorder.subprocess, "run", lambda args, **kw: calls.append(args) or Result(0, "12:00 Saved\nWROTE 3 file(s)\n"))
    assert real_noop_save("a.pbip") == "WROTE 3 file(s)"
    assert calls[0][-4:-2] == ["-PbipPath", os.path.abspath("a.pbip")]
    assert calls[0][calls[0].index("-File") + 1].endswith("noop_save.ps1")

    monkeypatch.setattr(recorder.subprocess, "run", lambda args, **kw: Result(1, "", "engine didn't start"))
    with pytest.raises(RuntimeError, match="engine didn't start"):
        real_noop_save("a.pbip")


def test_cli_record_new_with_refresh(tmp_path, monkeypatch):
    refreshed = []

    class FakeDashboard:
        def refresh_with_desktop(self, pbi_desktop_path=None):
            refreshed.append(pbi_desktop_path)

    def fake_build(path):
        _baseline(path)
        return FakeDashboard()

    monkeypatch.setattr(recorder, "RECORDINGS", str(tmp_path))
    monkeypatch.setattr(recorder, "build_default_baseline", fake_build)
    assert cli.main(["record", "f", "new", "--refresh", "--no-noop", "--desktop", "D.exe"]) == 0
    assert refreshed == ["D.exe"]


# --- Keeping local paths out of the repo -----------------------------------

def test_scrub_replaces_the_home_folder_in_every_form():
    home = r"C:\Users\someone"
    text = (r'File.Contents("C:\Users\someone\data\a.csv") C:/Users/someone/x '
            + json.dumps(r"C:\Users\someone\y") + r" c:\users\someone\z")
    assert report_module.scrub(text, home=home) == r'File.Contents("~\data\a.csv") ~/x "~\\y" ~\z'
    assert report_module.scrub("C:\\x", home="C:\\") == "C:\\x"


def test_committed_outputs_have_no_home_folder(tmp_path):
    home = os.path.expanduser("~")
    changes = [Change("t.tmdl", "/source", REPLACE, "a", f'File.Contents("{home}\\\\a.csv")')]
    write_reports(str(tmp_path), changes, title=home)
    learned = noise.NoiseList(str(tmp_path / "learned.json"))
    learned.learn(changes, source=home)
    learned.save()
    for name in ("changes.txt", "changes.patch.json", "report.html", "learned.json", "LEARNED.md"):
        text = (tmp_path / name).read_text(encoding="utf-8")
        assert home not in text and json.dumps(home)[1:-1] not in text, name


@pytest.mark.parametrize(("path", "ignored"), [
    ("tools/pbipgen/recordings/line_chart/work/baseline/baseline.pbip", True),
    ("tools/pbipgen/recordings/line_chart/02-legend/project/baseline.pbip", True),
    ("tools/pbipgen/recordings/line_chart/02-legend/changes.patch.json", False),
    ("tools/pbipgen/recordings/line_chart/session.json", False),
])
def test_snapshots_are_git_ignored(path, ignored):
    result = subprocess.run(["git", "check-ignore", "-q", "--no-index", path], check=False,
                            cwd=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    assert (result.returncode == 0) is ignored


@pytest.mark.parametrize(("old", "new"), [
    ({"a": [1, 2, 3, 4], "b": {"c": 1}, "x/y": 1}, {"a": [9], "b": {"d": [1, {"e": 2}]}, "x/y": 2}),
    ([1, 2], [1, 2, 3, {"a": None}]),
    ({"a": 1}, {"a": 1}),
])
def test_apply_patch_reproduces_the_new_document(old, new):
    patch = json_patches(list(diff_values(old, new, "f"))).get("f", [])
    assert apply_patch(old, patch) == new
    assert apply_patch({"x": 1}, [{"op": "add", "path": "", "value": new}]) == new
    assert apply_patch(new, [{"op": "remove", "path": ""}]) is None
