# Thin wrapper: every target calls scripts/dev.sh, so `make X` == `bash scripts/dev.sh X`.
# Recipe lines must be indented with a TAB character.
# The text after "##" on each target line is the help text for that command.

# Run recipes with bash, not sh (Git Bash on Windows, bash on Linux/WSL).
SHELL := bash
# Running plain `make` shows the command list.
.DEFAULT_GOAL := help
# Every target forwards to this script.
DEV := bash scripts/dev.sh

# These targets are commands, not files: run them even if a file with that name exists.
.PHONY: help setup check check-fast lint fmt test doctor clean

help: ## List commands
	@$(DEV) help

# Safe to re-run: it only creates what is missing.
setup: ## Create .venv (Python 3.11), install dev tools and git hooks, create .env
	@$(DEV) setup

# Definition of Done, item 1. Must be green before a PR merges.
check: ## Everything a pull request must pass (lint, repo rules, tests)
	@$(DEV) check

# Quick loop while coding; the full `make check` is still required before the PR.
check-fast: ## Same as check, without Spark and parity tests
	@$(DEV) check --fast

lint: ## ruff lint and format check
	@$(DEV) lint

fmt: ## ruff format and autofix
	@$(DEV) fmt

# ARGS is passed straight to pytest, for example: make test ARGS="-k scd2 -x"
test: ## pytest; extra args: make test ARGS="-k scd2"
	@$(DEV) test $(ARGS)

# PROFILE becomes --profile NAME only when set; ARGS adds flags such as --strict or --write-test.
doctor: ## Check this machine: make doctor PROFILE=native ARGS=--strict
	@$(DEV) doctor $(if $(PROFILE),--profile $(PROFILE)) $(ARGS)

clean: ## Remove caches and build/ (keeps data/ and .venv)
	@$(DEV) clean
