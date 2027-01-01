# pbipgen

A developer tool that records a feature made in Power BI Desktop and shows
exactly what changed in the saved project files. Later phases turn these
changes into powerbpy functions (see Part 6 of `CLAUDE_PLAN.md`). It is not part
of the installed package. Run it from the repo root with the project's virtual
environment: `.venv/Scripts/python -m tools.pbipgen <command>`.

## Recording a feature

```bash
python -m tools.pbipgen record line_chart new --refresh   # baseline (00) + automatic no-op save (01)
python -m tools.pbipgen record line_chart add-line-chart --note "Line chart: Date on X, Sum(Sales) on Y"
python -m tools.pbipgen record line_chart legend-top --note "Legend on, position Top"
```

No-op saves are automatic (`noop_save.ps1`, about 40 s each): Desktop opens,
waits for the model, saves and closes by itself. One runs after the baseline
and one before every change step (`--no-noop` skips it; `record <feature> noop`
runs one on its own). `--refresh` loads the baseline's data first, so Desktop
shows data while you work.

Each change step opens Desktop on `recordings/<feature>/work/baseline.pbip` and waits
until Desktop is closed. It then copies the saved project into
`NN-<label>/project/` and compares it with the previous step (the automatic no-op save). It writes:

- `changes.txt`: a readable list of changes, grouped by file
- `changes.patch.json`: RFC 6902 patches per file, which later phases use
- `report.html`: the same changes side by side, plus `--screenshot` if given

Make one change per step, and save before closing. If a step shows
"No changes", Desktop wasn't saved.

## Noise

Desktop rewrites things you didn't change when it saves: TMDL quoting,
compatibilityLevel, tab order, settings files. A `noop` step learns these
changes, and skips `.pbi/cache.abf` and `.pbi/localSettings.json` (per-user,
as in Desktop's own .gitignore). They become patterns (page, visual, table and column names and list
positions replaced by `*`) in `noise/learned.json`, and `noise/LEARNED.md` is
generated from it. Later diffs hide anything matching a pattern; `diff --all`
shows it anyway.

## What is committed

`work/` and every `NN-<label>/project/` stay on your computer (git-ignored).
They contain local data paths, and can be re-recorded. `session.json`, the
`changes.*` and `report.html` files, and the noise list are committed. Paths
under your home folder are written as `~` in them.

## Other commands

```bash
python -m tools.pbipgen diff OLD_FOLDER NEW_FOLDER [--all] [--out FOLDER]
python -m tools.pbipgen learn-noise BEFORE_FOLDER AFTER_NOOP_FOLDER
python -m tools.pbipgen textconv FILE          # normalised JSON/TMDL as text
python -m tools.pbipgen install-diff-driver    # sets git's "pbir" diff driver
```

To use the diff driver for a project outside the test snapshots, add for example
`my_dashboard/** diff=pbir` to `.git/info/attributes`. It is not set in
`.gitattributes`, because the snapshot tests compare exact text.
