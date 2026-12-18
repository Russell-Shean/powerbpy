"""Unit tests for Power BI Desktop's data cache (issue 32).

Covers the message printed by Dashboard.create(), the deletion of a stale
cache.abf whenever powerbpy changes the model, and refresh_with_desktop()
with Power BI Desktop replaced by a fake (the real thing runs in the
"Power BI Desktop screenshots" workflow).
"""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, protected-access, subprocess-run-check

import os
import subprocess
import sys
from importlib import resources
from pathlib import Path

import pytest

from powerbpy import Dashboard
from powerbpy import dashboard as dashboard_module

GEOJSON = "2019_53_WA_Counties9467365124727016.json"


def write_cache(dash):
    cache = Path(dash.data_cache_path)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(b"old cache")
    return cache


def test_cache_path_is_inside_the_semantic_model(dashboard):
    cache = Path(dashboard.data_cache_path)
    assert cache.name == "cache.abf"
    assert cache.parent.name == ".pbi"
    assert cache.parent.parent == Path(dashboard.semantic_model_folder_path)


def test_create_explains_how_to_load_the_data(tmp_path, capsys):
    Dashboard.create(str(tmp_path / "dash"))
    out = capsys.readouterr().out
    assert "refresh_with_desktop()" in out
    assert "Home > Refresh" in out


def test_new_dashboard_keeps_cache_out_of_git(dashboard):
    gitignore = Path(dashboard.project_folder_path) / ".gitignore"
    assert "**/.pbi/cache.abf" in gitignore.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# A stale cache is deleted whenever the model changes
# ---------------------------------------------------------------------------


def test_adding_a_csv_deletes_the_cache(dashboard, examples_data):
    cache = write_cache(dashboard)
    dashboard.add_local_csv(str(examples_data / "colony.csv"))
    assert not cache.exists()


def test_adding_a_tmdl_table_deletes_the_cache(dashboard):
    cache = write_cache(dashboard)
    dashboard.add_tmdl(add_default_datetable=True)
    assert not cache.exists()


def test_shape_map_measures_delete_the_cache(data_dashboard, examples_data):
    cache = write_cache(data_dashboard)
    data_dashboard.new_page("Map").add_shape_map(
        visual_id="map", data_source="wa_bigfoot_by_county", shape_file_path=str(examples_data / GEOJSON),
        map_title="Sightings", location_var="county", color_var="count",
        color_palette=["#000000", "#111111", "#222222"], height=400, width=500,
        x_position=0, y_position=0, add_legend=False,
        percentile_bin_breaks=[0, 0.33, 0.66, 1], filtering_var="season")
    assert not cache.exists()


def test_report_only_changes_keep_the_cache(data_dashboard):
    cache = write_cache(data_dashboard)
    page = data_dashboard.new_page("Text")
    page.add_text_box(text="Hello", visual_id="hello", height=50, width=200, x_position=0, y_position=0)
    assert cache.read_bytes() == b"old cache"


def test_invalidating_without_a_cache_is_harmless(dashboard):
    dashboard._invalidate_data_cache()
    assert not Path(dashboard.data_cache_path).exists()


# ---------------------------------------------------------------------------
# refresh_with_desktop()
# ---------------------------------------------------------------------------


@pytest.fixture
def fake_desktop(tmp_path, monkeypatch):
    """Pretend to be Windows with Power BI Desktop; record the PowerShell call.

    The fake "script" writes cache.abf into the project copy it was given,
    as Power BI Desktop does when it saves.
    """
    exe = tmp_path / "PBIDesktop.exe"
    exe.write_bytes(b"")
    calls = []

    def fake_run(args, **kwargs):
        calls.append(args)
        pbip = Path(args[args.index("-PbipPath") + 1])
        cache = pbip.parent / f"{pbip.stem}.SemanticModel" / ".pbi" / "cache.abf"
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(b"fresh cache")
        return subprocess.CompletedProcess(args, 0, stdout="ok", stderr="")

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(dashboard_module.subprocess, "run", fake_run)
    return {"exe": str(exe), "calls": calls}


def test_refresh_copies_only_the_cache_back(dashboard, fake_desktop):
    model = Path(dashboard.model_path)
    before = model.read_text(encoding="utf-8")

    path = dashboard.refresh_with_desktop(pbi_desktop_path=fake_desktop["exe"])

    assert Path(path) == Path(dashboard.data_cache_path)
    assert Path(path).read_bytes() == b"fresh cache"
    assert model.read_text(encoding="utf-8") == before


def test_refresh_runs_desktop_on_a_temporary_copy(dashboard, fake_desktop):
    dashboard.refresh_with_desktop(pbi_desktop_path=fake_desktop["exe"])
    args = fake_desktop["calls"][0]
    pbip = Path(args[args.index("-PbipPath") + 1])
    assert pbip.name == "test_dashboard.pbip"
    assert pbip.parent != Path(dashboard.project_folder_path)
    assert not pbip.exists()  # the temporary copy is cleaned up
    assert args[args.index("-PbiExe") + 1] == fake_desktop["exe"]
    assert Path(args[args.index("-File") + 1]).name == "refresh_and_save.ps1"


def test_refresh_does_not_copy_an_old_cache(dashboard, fake_desktop, monkeypatch):
    write_cache(dashboard)
    seen = {}
    fake_run = dashboard_module.subprocess.run

    def checking_run(args, **kwargs):
        pbip = Path(args[args.index("-PbipPath") + 1])
        seen["old cache copied"] = (pbip.parent / "test_dashboard.SemanticModel" / ".pbi" / "cache.abf").exists()
        return fake_run(args, **kwargs)

    monkeypatch.setattr(dashboard_module.subprocess, "run", checking_run)
    dashboard.refresh_with_desktop(pbi_desktop_path=fake_desktop["exe"])
    assert seen["old cache copied"] is False
    assert Path(dashboard.data_cache_path).read_bytes() == b"fresh cache"


def test_refresh_reports_desktop_failures(dashboard, fake_desktop, monkeypatch):
    def failing_run(args, **kwargs):
        return subprocess.CompletedProcess(args, 1, stdout="", stderr="Refreshing the data failed: bad path")

    monkeypatch.setattr(dashboard_module.subprocess, "run", failing_run)
    with pytest.raises(RuntimeError, match="bad path"):
        dashboard.refresh_with_desktop(pbi_desktop_path=fake_desktop["exe"])
    assert not Path(dashboard.data_cache_path).exists()


def test_refresh_needs_windows(dashboard, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    with pytest.raises(OSError, match="Windows"):
        dashboard.refresh_with_desktop()


def test_refresh_needs_power_bi_desktop(dashboard, tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(dashboard_module, "_DESKTOP_CANDIDATES", (str(tmp_path / "nope.exe"),))
    with pytest.raises(FileNotFoundError, match="Power BI Desktop wasn't found"):
        dashboard.refresh_with_desktop()
    with pytest.raises(FileNotFoundError, match="nope2.exe"):
        dashboard.refresh_with_desktop(pbi_desktop_path=str(tmp_path / "nope2.exe"))


def test_desktop_is_found_in_the_usual_places(tmp_path, monkeypatch):
    store = tmp_path / "PBIDesktopStore.exe"
    store.write_bytes(b"")
    monkeypatch.setattr(dashboard_module, "_DESKTOP_CANDIDATES", (str(tmp_path / "missing.exe"), str(store)))
    assert dashboard_module._find_power_bi_desktop() == str(store)


def test_refresh_script_ships_with_the_package():
    script = resources.files("powerbpy").joinpath("desktop_resources/refresh_and_save.ps1")
    text = script.read_text(encoding="utf-8")
    assert "cache.abf" in text
    assert "Invoke-ASCmd" in text


def test_refresh_gives_desktop_the_long_temp_path(dashboard, fake_desktop, monkeypatch):
    """Desktop refuses to save a project opened through an 8.3 short path
    (C:\\Users\\RUNNER~1\\... on GitHub's runners), so the path is expanded."""
    expanded = []
    real_realpath = os.path.realpath

    def fake_realpath(path, *args, **kwargs):
        expanded.append(path)
        return real_realpath(path, *args, **kwargs)

    monkeypatch.setattr(dashboard_module.os.path, "realpath", fake_realpath)
    dashboard.refresh_with_desktop(pbi_desktop_path=fake_desktop["exe"])
    args = fake_desktop["calls"][0]
    pbip = args[args.index("-PbipPath") + 1]
    temp_dirs = [path for path in expanded if "powerbpy-refresh-" in path]
    assert temp_dirs
    assert pbip.startswith(real_realpath(temp_dirs[0]))
