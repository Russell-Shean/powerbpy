"""Command line: ``python -m tools.pbipgen <command>`` (run from the repo root)."""

import argparse
import subprocess
import sys

from tools.pbipgen import noise as noise_module
from tools.pbipgen.diff import diff_projects
from tools.pbipgen.project import load_project, normalised_text
from tools.pbipgen.recorder import NOOP, Recording
from tools.pbipgen.report import change_list, write_reports


def _parser():
    parser = argparse.ArgumentParser(prog="python -m tools.pbipgen",
                                     description="Record Power BI Desktop changes and diff .pbip projects.")
    commands = parser.add_subparsers(dest="command", required=True)

    diff = commands.add_parser("diff", help="Compare two project folders")
    diff.add_argument("old")
    diff.add_argument("new")
    diff.add_argument("--all", action="store_true", help="Also show learned Desktop noise")
    diff.add_argument("--out", help="Also write changes.txt, changes.patch.json and report.html here")

    learn = commands.add_parser("learn-noise", help="Learn noise from a project and its no-op save")
    learn.add_argument("before")
    learn.add_argument("after")
    learn.add_argument("--source", default="manual")

    textconv = commands.add_parser("textconv", help="Print a file in normalised form (git diff driver)")
    textconv.add_argument("file")

    commands.add_parser("install-diff-driver",
                        help="Configure the 'pbir' git diff driver used by .gitattributes")

    record = commands.add_parser("record", help="Record a feature in Power BI Desktop")
    record.add_argument("feature", help="Folder name under tools/pbipgen/recordings")
    record.add_argument("step", help=f"'new' (build the baseline), '{NOOP}' (automatic no-op save) or a label for one change")
    record.add_argument("--note", default="", help="What you changed in Desktop")
    record.add_argument("--screenshot", help="A screenshot to include in the report")
    record.add_argument("--desktop", help="Path to PBIDesktop.exe")
    record.add_argument("--no-noop", action="store_true",
                        help="Skip the automatic no-op save before a change (and after 'new')")
    record.add_argument("--refresh", action="store_true",
                        help="With 'new': load the data in Desktop first, so it opens with data")
    return parser


def main(argv=None):
    """Run one command; returns the exit code."""
    args = _parser().parse_args(argv)

    if args.command == "diff":
        changes = diff_projects(load_project(args.old), load_project(args.new))
        real, noise = (changes, []) if args.all else noise_module.NoiseList().split(changes)
        sys.stdout.write(change_list(real, noise))
        if args.out:
            write_reports(args.out, real, title=f"{args.old} -> {args.new}", noise=noise)
    elif args.command == "learn-noise":
        noise_list = noise_module.NoiseList()
        new_patterns = noise_list.learn(
            diff_projects(load_project(args.before), load_project(args.after)), args.source)
        noise_list.save()
        print(f"{len(new_patterns)} new noise pattern(s); {len(noise_list.entries)} in total.")
    elif args.command == "textconv":
        sys.stdout.buffer.write(normalised_text(args.file).encode("utf-8"))
    elif args.command == "install-diff-driver":
        command = f'"{sys.executable}" -m tools.pbipgen textconv'
        subprocess.run(["git", "config", "diff.pbir.textconv", command], check=True)
        print(f"git config diff.pbir.textconv {command}")
    else:
        return _record(args)
    return 0


def _record(args):
    # pylint: disable=import-outside-toplevel
    from tools.pbipgen import recorder as recorder_module

    recording = Recording(args.feature)

    def noop_desktop(pbip):
        print("Automatic no-op save: Desktop opens, saves and closes by itself (about a minute)...")
        return recorder_module.noop_save(pbip, desktop=args.desktop)

    def open_desktop(pbip):
        print(f"Desktop is opening. Make the change '{args.step}', save (Ctrl+S), then close Desktop.")
        recorder_module.wait_for_desktop(pbip, desktop=args.desktop)

    def report_noop(step):
        print(f"No-op save {step['folder']}: {step.get('desktop', '')}; "
              f"{step['noise']} change(s), {step['learned_patterns']} new noise pattern(s) "
              "(tools/pbipgen/noise/LEARNED.md).")

    if args.step == "new":
        def build_and_refresh(path):
            recorder_module.build_default_baseline(path).refresh_with_desktop(pbi_desktop_path=args.desktop)
        step = recording.new(build=build_and_refresh if args.refresh else recorder_module.build_default_baseline,
                             noop_desktop=noop_desktop, auto_noop=not args.no_noop)
        print(f"Baseline saved in {recording.folder}/{step['folder']}.")
        for later in recording.steps[1:]:
            report_noop(later)
        print(f"Next: `python -m tools.pbipgen record {args.feature} <label> --note \"...\"` "
              "for one change in Desktop.")
        return 0

    before = len(recording.steps)
    step, real, noise = recording.record(args.step, note=args.note, open_desktop=open_desktop,
                                         noop_desktop=noop_desktop, screenshot=args.screenshot,
                                         auto_noop=not args.no_noop)
    for earlier in recording.steps[before:-1]:
        report_noop(earlier)
    if step["kind"] == NOOP:
        report_noop(step)
    else:
        sys.stdout.write(recording.summary(real, noise))
    print(f"Report: {recording.folder}/{step['folder']}/report.html")
    return 0
