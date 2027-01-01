"""Record features made in Power BI Desktop, one saved change at a time.

A recording lives in ``tools/pbipgen/recordings/<feature>/``::

    session.json        the steps so far
    work/               the live project Desktop edits
    00-baseline/        snapshot built by powerbpy
    01-noop/            snapshot after a no-op save (noise is learned from it)
    02-<label>/         snapshot after one change, plus changes.txt,
                        changes.patch.json and report.html

Each snapshot is a copy of the saved project files (without the data cache) in
``NN-<label>/project/``. Diffs are always between the saved files, never between
screens. ``work/`` and the ``project/`` copies stay on this computer
(git-ignored): they hold local data paths, and can be re-recorded. The diffs,
reports and session.json are committed; paths under the home folder in them
are written as ``~``.
"""

import datetime
import json
import os
import shutil
import subprocess
import sys
import time

from tools.pbipgen import noise as noise_module
from tools.pbipgen.diff import diff_projects
from tools.pbipgen.project import SKIPPED_FILES, load_project
from tools.pbipgen.report import change_list, scrub, write_reports

HERE = os.path.dirname(os.path.abspath(__file__))
RECORDINGS = os.path.join(HERE, "recordings")
REPO = os.path.dirname(os.path.dirname(HERE))
PROJECT_NAME = "baseline"
NOOP = "noop"
AUTO_NOOP_NOTE = "automatic no-op save"
NOOP_SCRIPT = os.path.join(HERE, "noop_save.ps1")


def build_default_baseline(path):
    """Build the default baseline: the sales CSV and one empty page."""
    # Imported here so the rest of the tool works without powerbpy installed.
    from powerbpy import Dashboard  # pylint: disable=import-outside-toplevel

    dashboard = Dashboard.create(path)
    dashboard.add_local_csv(os.path.join(REPO, "examples", "data", "sales_final_dataset.csv"))
    dashboard.new_page("Page 1")
    return dashboard


def wait_for_desktop(pbip_path, *, desktop=None, poll=2.0, start_timeout=180):
    """Open *pbip_path* in Power BI Desktop and return when every Desktop window is closed."""
    # pylint: disable=import-outside-toplevel
    from powerbpy.dashboard import _find_power_bi_desktop

    executable = _find_power_bi_desktop(desktop)
    with subprocess.Popen([executable, os.path.abspath(pbip_path)]):
        # The Store launcher exits at once, so wait on PBIDesktop.exe itself.
        deadline = time.monotonic() + start_timeout
        while not _desktop_running():
            if time.monotonic() > deadline:
                raise TimeoutError("Power BI Desktop didn't start")
            time.sleep(poll)
        while _desktop_running():
            time.sleep(poll)


def noop_save(pbip_path, *, desktop=None):
    """Open *pbip_path* in Desktop, save it without changes and close it (noop_save.ps1).

    Returns the script's last line: ``WROTE <n> file(s)`` or ``NOTHING WRITTEN``.
    """
    # pylint: disable=import-outside-toplevel
    from powerbpy.dashboard import _find_power_bi_desktop

    executable = _find_power_bi_desktop(desktop)
    powershell = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                              "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-File", NOOP_SCRIPT, "-PbipPath", os.path.abspath(pbip_path), "-PbiExe", executable],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"The no-op save failed: {result.stderr.strip() or result.stdout.strip()}")
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    return lines[-1] if lines else ""


def _desktop_running():
    output = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq PBIDesktop.exe", "/NH"],
        capture_output=True, text=True, check=False,
    ).stdout
    return "PBIDesktop.exe" in output


class Recording:
    """One feature's recording folder."""

    def __init__(self, feature, root=None):
        self.feature = feature
        self.folder = os.path.join(root or RECORDINGS, feature)
        self.work = os.path.join(self.folder, "work", PROJECT_NAME)
        self.session_path = os.path.join(self.folder, "session.json")
        self.steps = []
        if os.path.exists(self.session_path):
            with open(self.session_path, "r", encoding="utf-8") as file:
                self.steps = json.load(file)["steps"]

    @property
    def pbip(self):
        """The live project's .pbip file."""
        return os.path.join(self.work, f"{PROJECT_NAME}.pbip")

    def snapshot_folder(self, step):
        """The folder of one step's snapshot."""
        return os.path.join(self.folder, step["folder"], "project")

    def _save_session(self):
        with open(self.session_path, "w", encoding="utf-8", newline="\n") as file:
            file.write(scrub(json.dumps({"feature": self.feature, "steps": self.steps}, indent=2)) + "\n")

    def _snapshot(self, label, kind, note):
        number = len(self.steps)
        step = {
            "number": number,
            "folder": f"{number:02d}-{label}",
            "kind": kind,
            "note": note,
            "time": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        target = self.snapshot_folder(step)
        if os.path.exists(target):
            raise FileExistsError(f"{target} already exists")
        shutil.copytree(self.work, target, ignore=shutil.ignore_patterns(*SKIPPED_FILES))
        self.steps.append(step)
        self._save_session()
        return step

    def new(self, build=build_default_baseline, note="powerbpy baseline", *,
            noop_desktop=None, noise_list=None, auto_noop=True):
        """Build the baseline into work/, snapshot it as step 00, then do a no-op save (step 01)."""
        if self.steps:
            raise FileExistsError(f"{self.folder} already has a recording")
        os.makedirs(os.path.dirname(self.work), exist_ok=True)
        build(self.work)
        step = self._snapshot("baseline", "baseline", note)
        if auto_noop:
            self.record(NOOP, note=AUTO_NOOP_NOTE, noop_desktop=noop_desktop, noise_list=noise_list)
        return step

    def record(self, label, *, note="", open_desktop=None, noop_desktop=None,  # pylint: disable=too-many-arguments
               noise_list=None, screenshot=None, auto_noop=True):
        """Record one step and compare it with the previous one.

        A *label* of ``"noop"`` is an automatic no-op save (*noop_desktop*, by
        default :func:`noop_save`): its changes are learned as noise. Any other
        label opens Desktop for you (*open_desktop*, by default
        :func:`wait_for_desktop`) to make one change, save and close; unless
        *auto_noop* is false, an automatic no-op save runs first, so the
        change is compared with a project Desktop has just saved.
        Returns (step, changes, noise changes).
        """
        if not self.steps:
            raise RuntimeError("Run `record new` first")
        if label == NOOP:
            return self._step(NOOP, note, noop_desktop or noop_save, noise_list, screenshot)
        if auto_noop:
            self._step(NOOP, AUTO_NOOP_NOTE, noop_desktop or noop_save, noise_list, None)
        elif not any(step["kind"] == NOOP for step in self.steps):
            print("Warning: no no-op save yet, so Desktop's noise can't be hidden.", file=sys.stderr)
        return self._step(label, note, open_desktop or wait_for_desktop, noise_list, screenshot)

    def _step(self, label, note, open_desktop, noise_list, screenshot):
        # pylint: disable=too-many-locals
        previous = self.steps[-1]
        output = open_desktop(self.pbip)
        kind = NOOP if label == NOOP else "change"
        step = self._snapshot(label, kind, note)
        if isinstance(output, str) and output:
            step["desktop"] = output

        changes = diff_projects(load_project(self.snapshot_folder(previous)),
                                load_project(self.snapshot_folder(step)))
        noise_list = noise_list or noise_module.NoiseList()
        if kind == NOOP:
            new_patterns = noise_list.learn(changes, source=f"{self.feature}/{step['folder']}")
            noise_list.save()
            step["learned_patterns"] = len(new_patterns)
            real, noise = [], changes
        else:
            real, noise = noise_list.split(changes)
        step["changes"] = len(real)
        step["noise"] = len(noise)
        self._save_session()

        folder = os.path.join(self.folder, step["folder"])
        screenshots = []
        if screenshot:
            shutil.copy(screenshot, os.path.join(folder, "screenshot.png"))
            screenshots.append((f"{step['folder']} in Desktop", "screenshot.png"))
        write_reports(folder, noise if kind == NOOP else real,
                      title=f"{self.feature}: {previous['folder']} -> {step['folder']}",
                      noise=() if kind == NOOP else noise, screenshots=screenshots)
        return step, real, noise

    def summary(self, real, noise):
        """Readable change list for the console."""
        return change_list(real, noise)
