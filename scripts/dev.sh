#!/usr/bin/env bash
# Developer commands. The Makefile calls this script, so `make X` and `bash scripts/dev.sh X` are the same.

# -e stop on the first failing command, -u error on unset variables,
# -o pipefail a pipeline fails if any command in it fails.
set -euo pipefail
# Shared helpers: cd to the repo root, unset PYTHONPATH, die, venv_python, test_dirs.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

# Help text for `make help` or an unknown command.
usage() {
  cat <<'EOF'
Usage: make <command>            (no make? bash scripts/dev.sh <command> [args])

  setup     create .venv (Python 3.11), install dev tools and git hooks, create .env
  check     everything a pull request must pass            [--fast: skip Spark/parity tests]
  lint      ruff lint and format check
  fmt       ruff format and autofix
  test      pytest                                           [any pytest arguments]
  doctor    check this machine against the active profile   [--profile NAME] [--strict] [--write-test]
  clean     remove caches and build/ (keeps data/ and .venv)

Later steps add: mock-up, phase1-up, demo, doc, ...
EOF
}

# Find a Python 3.11 interpreter and print the command that starts it.
# "py -3.11" is the Windows launcher; the others are common names on Linux and macOS.
find_python311() {
  local candidate
  for candidate in "py -3.11" python3.11 python3 python; do
    # $candidate is unquoted on purpose, so "py -3.11" splits into a command and an argument.
    # shellcheck disable=SC2086
    if $candidate -c 'import sys; sys.exit(sys.version_info[:2] != (3, 11))' >/dev/null 2>&1; then
      echo "$candidate"
      return 0
    fi
  done
  return 1
}

# Set PY to the venv's Python, or stop with a hint to run setup first.
require_venv() {
  PY="$(venv_python)" || die "no .venv yet: run 'make setup' (or bash scripts/dev.sh setup if no make)"
}

# First argument is the command (default: help); the rest are passed on to it.
cmd="${1:-help}"
# shift fails when there are no arguments; `|| true` keeps set -e from stopping the script.
shift || true

case "$cmd" in
  setup)
    # Create the venv only if it doesn't exist yet, so setup is safe to re-run.
    if ! venv_python >/dev/null; then
      py="$(find_python311)" || die "Python 3.11 not found. Install 3.11.9 (PySpark workers crash on 3.12 on Windows)."
      echo "Creating .venv with: $py"
      # shellcheck disable=SC2086
      $py -m venv .venv
    fi
    require_venv
    "$PY" -m pip install --upgrade pip
    "$PY" -m pip install -r requirements-dev.txt
    # Register the git hook so .pre-commit-config.yaml runs on every commit.
    "$PY" -m pre_commit install
    # Never overwrite an existing .env: it may already hold your secrets.
    if [[ ! -f .env ]]; then
      cp .env.example .env
      echo "Created .env from .env.example. Fill in values when a step needs them."
    fi
    echo "setup done. Next: make check && make doctor (or bash scripts/dev.sh check && bash scripts/dev.sh doctor if no make)"
    ;;
  check)
    # exec replaces this shell, so check.sh's exit code becomes the exit code of `make check`.
    exec bash scripts/check.sh "$@"
    ;;
  lint)
    # Read-only: reports problems but changes no files.
    require_venv
    "$PY" -m ruff check . && "$PY" -m ruff format --check .
    ;;
  fmt)
    # Rewrites files: format first, then apply lint autofixes (sorted imports, modern syntax...).
    require_venv
    "$PY" -m ruff format . && "$PY" -m ruff check --fix .
    ;;
  test)
    require_venv
    if (($#)); then
      # Arguments given (make test ARGS="..."): pass them straight to pytest.
      "$PY" -m pytest "$@"
    else
      # No arguments: run every test folder that exists.
      mapfile -t dirs < <(test_dirs)
      if ((${#dirs[@]} == 0)); then echo "no test folders yet"; exit 0; fi
      "$PY" -m pytest "${dirs[@]}"
    fi
    ;;
  doctor)
    # doctor.py uses only the standard library, so it can run before setup with the system Python.
    py="$(venv_python || true)"
    [[ -n "$py" ]] || py="$(command -v python3 || command -v python)"
    exec "$py" scripts/doctor.py "$@"
    ;;
  clean)
    rm -rf build .pytest_cache .ruff_cache
    # Delete __pycache__ folders everywhere except inside .venv.
    # -prune stops find from walking into the folders it is about to delete.
    find . -path ./.venv -prune -o -type d -name __pycache__ -prune -exec rm -rf {} +
    echo "removed caches and build/"
    ;;
  help | -h | --help)
    usage
    ;;
  *)
    usage
    die "unknown command: $cmd"
    ;;
esac
