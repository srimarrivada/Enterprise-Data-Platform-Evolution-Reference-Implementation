# P0-01: Repository Hygiene

| | |
|---|---|
| Phase | **0. Bootstrap** |
| Status | **Built** |
| Branch + PR | `main` _(bootstrap exception: no `main` exists yet to open a PR against)_ |
| Commit | `chore(p0-01): gitignore, gitattributes, editorconfig, license, README + status table` |
| Design | NFR-07 (no secrets in the repo). Implementation rule "Never commit" |
| Tools | Git for Windows (**Git Bash**) |

## Objective

Start a clean repository that can't leak secrets or generated data, and keeps line endings stable on Windows,
WSL and Linux containers.

## Design Decisions

- **`.gitattributes` owns line endings** (`core.autocrlf false`): Shell scripts stay LF so they run in WSL and
  containers; `.cmd`/`.ps1` stay CRLF so Windows runs them correctly.
- **Profiles are committed, secrets aren't:** `config/env/*.env` (P0-02) hold hosts and ports only; passwords
  live in `.env`, which is ignored.
- **Tableau:** `.twb` (XML, no data) is committed; `.twbx`/`.hyper` (data) are not.
- **Terraform lock files are committed** (reproducible provider versions); state and `*.tfvars` are not.
- **README links only to things that exist:** Phase folders are plain text until the step that creates them.
- **Comments in `.gitignore` go on their own line,** because text after a pattern becomes part of the pattern.
- **VS Code saves LF for this repo** through `.vscode/settings.json` (workspace setting, not a user setting),
  because VS Code creates new files with CRLF on Windows even with EditorConfig installed.

## Files Added

```text
.gitignore  .gitattributes  .editorconfig  .vscode/settings.json  LICENSE  README.md
docs/implementation/10-phase0/P0-01-repo-hygiene.md
docs/screenshots/phase0/P0-01-eol.png  P0-01-ignore.png  P0-01-repo-home.png  P0-01-branch-rules.png
```

## Code

<!-- include: .gitignore -->
<!-- include: .gitattributes -->
<!-- include: .editorconfig -->
<!-- include: .vscode/settings.json -->
<!-- include: README.md -->

## How to Run

### A. Laptop _(Git Bash)_

```bash
mkdir -p data/lake && touch .env data/lake/x.parquet && mkdir -p build && touch build/x.md
git status --short                  # .env, data/ and build/ don't appear
git check-ignore -v .env data/lake/x.parquet build/x.md
git ls-files --eol                  # every text file: i/lf w/lf
rm -rf data build .env
```

## Expected Output

- `git check-ignore -v` prints the matching `.gitignore` rule for each of the three paths.
- `git status` doesn't list `.env`, `data/` or `build/`.
- `git ls-files --eol` shows `i/lf w/lf` for every text file.

## Evidence

Reference run on the author's machine. Your output may differ in paths.

![P0-01-1: line endings normalised to LF](../../screenshots/phase0/P0-01-eol.png)

![P0-01-2: secrets and generated data are ignored](../../screenshots/phase0/P0-01-ignore.png)

![P0-01-3: README and status table on GitHub](../../screenshots/phase0/P0-01-repo-home.png)

![P0-01-4: main protected (PR required, linear history, no force push)](../../screenshots/phase0/P0-01-branch-rules.png)

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `warning: LF will be replaced by CRLF` | Global `core.autocrlf=true` | `git config core.autocrlf false` in this repo |
| Every file shows as modified after adding `.gitattributes` | Files committed before normalisation | `git add --renormalize . && git commit` |
| `git ls-files --eol` shows `i/lf w/crlf` | Files saved with CRLF before `.gitattributes` existed | Clean tree only: `git rm -r --cached -q . && git reset --hard HEAD`; install the EditorConfig extension in VS Code |
| `.sh` fails in WSL with `$'\r': command not found` | Script saved with CRLF | Re-save as LF; `.gitattributes` prevents it from now on |
| An ignore rule has no effect | Text after a pattern is part of the pattern in `.gitignore` | Put comments on their own line |
| Hadoop/Spark scripts fail on the repo path | Path contains spaces or is very long | Keep the repo at a short path without spaces, e.g. `D:\Projects\...` |
| New files saved with CRLF in VS Code | VS Code's Windows default for new files | `.vscode/settings.json` sets `"files.eol": "\n"` for this repo; reload the window |
| `w/crlf` on a file not committed yet | Saved before `.vscode/settings.json` existed | Click CRLF in the VS Code status bar → LF → save, or `dos2unix <file>` |

## Done Checklist

- [x] `git status` clean of `.env` and `data/`
- [x] Line endings LF
- [x] README renders on GitHub
- [x] `main` protected
- [x] Step chapter written
