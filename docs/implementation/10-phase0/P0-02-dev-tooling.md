# P0-02: Developer Tooling

| | |
|---|---|
| Phase | **0. Bootstrap** |
| Status | **Built** |
| Branch | `p0-02-dev-tooling` |
| PR | #1 |
| Commit | `chore(p0-02): Makefile, dev.sh, check.sh, doctor.py, env profiles, pre-commit, root pyproject` |
| Design | Implementation rules: run modes, test markers, Definition of Done; NFR-07 (no secrets in git) |
| Tools | **Git Bash**, **make** (optional), **Python 3.11**, **ruff**, **pytest**, **pre-commit** |

## Objective

One command for every developer task, with or without `make`. One check that every pull request must pass.
A profile per run mode, and a doctor that reports what's wrong with the machine before a step fails.

## Design Decisions

- **`scripts/dev.sh` does the work; the `Makefile` only forwards to it,** so machines without make behave the same.
- **Profiles are committed; secrets are not.** `config/env/` holds hosts, ports and backend choices. `.env` holds
  the profile choice and secrets. `check.sh` fails if a profile contains a literal password, secret, token or key.
- **One loader for every consumer:** `scripts/edp_env.py` (standard library only) serves `doctor.py` and pytest.
  The framework reads the same files from P0-09.
- **Tests that need infrastructure carry a marker** and skip automatically when it isn't reachable, so `make check`
  passes on a laptop and runs more on a full machine.
- **Scripts unset `PYTHONPATH`,** because the user-level `%SPARK_HOME%\python` entry shadows the venv's PySpark.
  In WSL, the scripts ignore the Windows `.venv`.
- **Every command and its documentation must work without make.** CI calls `bash scripts/check.sh` directly (P0-03).

## Files Added or Changed

```text
Repo root (new):   pyproject.toml  requirements-dev.txt  Makefile  conftest.py
                   .env.example  .pre-commit-config.yaml  .vscode/extensions.json
Repo root (changed): README.md (Prerequisites, Developer Setup with make and no-make commands)
config/env/ (new): local.env  native.env  native-wsl.env  docker.env  azure.env  aws.env
scripts/ (new):    lib.sh  dev.sh  check.sh  edp_env.py  doctor.py  tests/test_edp_env.py
docs/ (new):       implementation/10-phase0/P0-02-dev-tooling.md
                   screenshots/phase0/P0-02-make-check.png
                   screenshots/phase0/P0-02-doctor-local.png
                   screenshots/phase0/P0-02-doctor-native.png
Not committed:     .env  .venv/
```

## Code

<!-- include: pyproject.toml -->
<!-- include: requirements-dev.txt -->
<!-- include: Makefile -->
<!-- include: scripts/lib.sh -->
<!-- include: scripts/dev.sh -->
<!-- include: scripts/check.sh -->
<!-- include: scripts/edp_env.py -->
<!-- include: scripts/doctor.py -->
<!-- include: conftest.py -->
<!-- include: scripts/tests/test_edp_env.py -->
<!-- include: config/env/local.env -->
<!-- include: config/env/native.env -->
<!-- include: config/env/native-wsl.env -->
<!-- include: config/env/docker.env -->
<!-- include: config/env/azure.env -->
<!-- include: config/env/aws.env -->
<!-- include: .env.example -->
<!-- include: .pre-commit-config.yaml -->
<!-- include: .env.example -->
<!-- include: .pre-commit-config.yaml -->
<!-- include: .vscode/extensions.json -->

## How to Run

### A. Laptop [Git Bash]

```bash
bash scripts/dev.sh setup
make check
make doctor
```

### B. Native Windows [Git Bash] and WSL [WSL]

```bash
make doctor PROFILE=native                                  # Windows side
python3 scripts/doctor.py --profile native-wsl              # inside WSL, from /mnt/d/Projects/...
```

## Expected Output

Results depend on what's installed and running, so check the pattern, not the counts.

- `make check`: ruff ok; all repository rules ok; every test in `scripts/tests` passes; ends with "check passed".
- `make doctor` (local profile): exit code 0 (no FAIL lines).
  - OK for Python 3.11, the venv, the repo path and `.env`.
  - Java is OK if installed, otherwise WARN (Spark tests are skipped).
  - PySpark is INFO until P1-04; Mock HCM is WARN until P0-08.
- `make doctor PROFILE=native` (Windows with the native tools):
  - Configuration checks (HADOOP_HOME, fs.defaultFS, hdfs-site.xml settings) are OK, or WARN with the step that needs them.
  - Services that aren't running show WARN with the step that needs them; use `--strict` to make them FAIL.
  - `Unset values` lists `.env` entries to fill in later.
  - FAIL means a misconfiguration to fix now, e.g. `HADOOP_HOME` pointing at winutils.

## Evidence

Reference run on the author's machine. Your output may differ in paths and counts.

![P0-02-1: make check passes](../../screenshots/phase0/P0-02-make-check.png)

![P0-02-2: make doctor, local profile](../../screenshots/phase0/P0-02-doctor-local.png)

![P0-02-3: make doctor, native profile](../../screenshots/phase0/P0-02-doctor-native.png)

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `make: command not found` | make not installed (it's optional) | Run `bash scripts/dev.sh <command>`, or `winget install ezwinports.make` and reopen Git Bash |
| `Makefile: *** missing separator` | Recipe indented with spaces | Indent recipe lines with a TAB |
| `Python 3.11 not found` | No 3.11 for the `py` launcher | Install Python 3.11.9; check with `py -0p` |
| Commit aborted, files modified by hooks | end-of-file-fixer or ruff fixed files | `git add -A` and commit again |
| `make check`: ruff format would reformat | Formatting differs from ruff | `make fmt`, then commit |
| doctor: `HADOOP_HOME ... missing bin/winutils.exe` | HADOOP_HOME points at `D:\hadoop-winutils` | Point it at the full Hadoop install |
| doctor in WSL runs the Windows Python | Used `make doctor` inside WSL | Use `python3 scripts/doctor.py --profile native-wsl` |
| pytest: `No module named 'edp_env'` | `scripts/` not on the import path | `pythonpath = ["scripts"]` in `[tool.pytest.ini_options]` |
| `cp: cannot stat '.env.example'` during setup | File not created yet | Create `.env.example`, then `cp .env.example .env` |
| doctor: services "timed out" on Windows | Service not running (Windows retries closed local ports) | Start the service, or ignore until the step that needs it |  
| VS Code: `Import "edp_env" could not be resolved` | Pylance doesn't read pytest settings | `[tool.pyright] extraPaths = ["scripts"]`; select `.venv` as interpreter; reload window |
| pre-commit `check-json` fails on `.vscode/settings.json` | VS Code settings allow comments; plain JSON doesn't | `exclude: '^\.vscode/'` on the `check-json` hook |

## Done Checklist

- [x] `make check` green
- [x] `make doctor` exit 0 (local)
- [x] Pre-commit hook installed
- [x] Step chapter written
- [x] Evidence screenshots
