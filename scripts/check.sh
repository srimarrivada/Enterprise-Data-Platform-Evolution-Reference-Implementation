#!/usr/bin/env bash
# Everything a pull request must pass before merge (Definition of Done, item 1).
# Usage: bash scripts/check.sh [--fast]       --fast skips Spark and parity tests
# Every check runs even after a failure, so one run lists all problems at once.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
PY="$(venv_python)" || die "no .venv yet: run 'make setup'"

FAST=0
if [[ "${1:-}" == "--fast" ]]; then FAST=1; fi

# Failed check names, printed together at the end.
failures=()
# Output helpers: section header, passed check, failed check (recorded in failures).
section() { printf '\n== %s\n' "$1"; }
pass() { printf '  ok    %s\n' "$1"; }
flag() { printf '  FAIL  %s\n' "$1"; failures+=("$1"); }

# ---------------------------------------------------------------- 1. lint

section "1/3 Lint and format (ruff)"
# Check only; `make fmt` applies the fixes.
if "$PY" -m ruff check . && "$PY" -m ruff format --check .; then
  pass "ruff"
else
  flag "ruff (fix with: make fmt)"
fi

# ---------------------------------------------------------------- 2. repository rules

section "2/3 Repository rules"

# Rule a: .env holds secrets and must never be tracked by git (NFR-07).
if git ls-files --error-unmatch .env >/dev/null 2>&1; then
  flag ".env is tracked (git rm --cached .env)"
else
  pass ".env not tracked"
fi

# Rule b: no CRLF line endings, in the index (i/crlf) or the working tree (w/crlf).
# Files that .gitattributes marks as eol=crlf on purpose (for example .cmd scripts) are allowed.
# CRLF breaks bash scripts in WSL and Docker.
bad_eol="$(git ls-files --eol | grep -E '(^i/crlf|w/crlf)' | grep -v 'eol=crlf' || true)"
if [[ -n "$bad_eol" ]]; then
  echo "$bad_eol"
  flag "CRLF line endings (see P0-01 troubleshooting)"
else
  pass "line endings"
fi

# Rule c: committed profiles hold no literal secrets.
# Matches keys ending in PASSWORD, SECRET, TOKEN or _KEY whose value doesn't start with "$".
# ${NAME} references (filled in from .env) and empty values are allowed.
secrets="$(grep -nE '^[A-Z0-9_]*(PASSWORD|SECRET|TOKEN|_KEY)=[^$]' config/env/*.env 2>/dev/null || true)"
if [[ -n "$secrets" ]]; then
  echo "$secrets"
  flag "literal secrets in config/env (move them to .env, reference them as \${NAME})"
else
  pass "profiles hold no secrets"
fi

# Rule d: the Spark engine uses the DataFrame API only (no RDDs, no direct SparkContext),
# so it keeps working with Spark Connect and Databricks. Add "edp: allow" to a line to exempt it.
spark_dir="framework/src/edp_framework/engines/spark"
if [[ -d "$spark_dir" ]]; then
  rdd="$(grep -rnE '\.rdd\b|sparkContext' --include='*.py' "$spark_dir" | grep -v 'edp: allow' || true)"
  if [[ -n "$rdd" ]]; then
    echo "$rdd"
    flag "DataFrame-only rule (no .rdd / sparkContext in the Spark engine)"
  else
    pass "DataFrame-only rule"
  fi
else
  pass "DataFrame-only rule (no Spark engine yet)"
fi

# Rule e: no tracked file over 500 KB (.docx excepted: the generated implementation document).
# Uses Python for portable file sizes on Windows and Linux; -z handles names with spaces.
large="$("$PY" - <<'EOF'
import os
import subprocess

files = subprocess.run(["git", "ls-files", "-z"], capture_output=True, text=True, check=True).stdout.split("\0")
for f in files:
    if f and not f.endswith(".docx") and os.path.isfile(f) and os.path.getsize(f) > 500 * 1024:
        print(f"  {f} ({os.path.getsize(f) // 1024} KB)")
EOF
)"
if [[ -n "$large" ]]; then
  echo "$large"
  flag "files over 500 KB (compress screenshots; never commit data)"
else
  pass "no files over 500 KB"
fi

# ---------------------------------------------------------------- 3. tests

section "3/3 Tests"
mapfile -t dirs < <(test_dirs)
if ((${#dirs[@]} == 0)); then
  pass "no test folders yet"
else
  args=(-q)
  if ((FAST)); then args+=(-m "not spark and not parity"); fi
  # Turn off set -e for this command, so a pytest failure is recorded instead of ending the script.
  set +e
  "$PY" -m pytest "${args[@]}" "${dirs[@]}"
  rc=$?
  set -e
  # pytest exit codes: 0 all passed, 5 no tests collected, anything else is a failure.
  case $rc in
    0) pass "pytest" ;;
    5) pass "pytest (no tests collected yet)" ;;
    *) flag "pytest (exit $rc)" ;;
  esac
fi

# ---------------------------------------------------------------- summary

echo
if ((${#failures[@]})); then
  printf 'check FAILED:\n'
  printf '  - %s\n' "${failures[@]}"
  exit 1
fi
echo "check passed"
