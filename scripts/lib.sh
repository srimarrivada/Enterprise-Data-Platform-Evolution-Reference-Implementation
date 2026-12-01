# Shared helpers for dev.sh and check.sh. Sourced, not run.
# Because it is sourced, the cd and unset below also apply to the calling script.

# Work from the repo root, whatever folder the command was started from.
cd "$(dirname "${BASH_SOURCE[0]}")/.."

# A user-level PYTHONPATH=%SPARK_HOME%\python would shadow the venv's pyspark.
unset PYTHONPATH

# Print an error to stderr and stop the calling script with exit code 1.
die() {
  echo "error: $*" >&2
  exit 1
}

# Print the project venv's Python. In WSL the Windows .venv is ignored (it's a Windows interpreter).
# Prints nothing and returns 1 when no usable venv exists yet.
venv_python() {
  # Linux and WSL: only a Linux venv layout (.venv/bin/python) can run here.
  if [[ "$(uname -s)" == Linux* ]]; then
    [[ -x .venv/bin/python ]] && { echo ".venv/bin/python"; return 0; }
    return 1
  fi
  # Windows (Git Bash): venvs put the interpreter in .venv/Scripts/python.exe.
  [[ -x .venv/Scripts/python.exe ]] && { echo ".venv/Scripts/python.exe"; return 0; }
  # Other systems (for example macOS) use the POSIX layout.
  [[ -x .venv/bin/python ]] && { echo ".venv/bin/python"; return 0; }
  return 1
}

# Print every test folder that exists. New packages add their folder here.
test_dirs() {
  local d
  # nullglob: a pattern that matches nothing expands to nothing, not to the literal pattern text.
  shopt -s nullglob
  for d in scripts/tests framework/tests mock-workday/tests phase*/tests phase*/*/tests aws-variant/tests; do
    if [[ -d "$d" ]]; then echo "$d"; fi
  done
  shopt -u nullglob
  # Always succeed, even when the last folder checked doesn't exist (set -e in callers).
  return 0
}
