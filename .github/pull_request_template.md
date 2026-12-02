## Step

<!-- Step ID and one line on what this PR delivers, e.g. "P1-05: SCD2 worker dimension" -->
P?-??:

## Definition of Done

- [ ] PR title is the planned commit message: `type(step-id): description`
- [ ] `make check` passes locally (or `bash scripts/check.sh`), with both engines where they apply
- [ ] CI is green
- [ ] Step chapter written in `docs/implementation/` (objective, files, how to run, expected output, troubleshooting)
- [ ] Screenshots in `docs/screenshots/phaseN/` (lowercase `.png`, each ≤ 500 KB) if the step has output to show
- [ ] Benchmark JSON in `docs/benchmarks/results/` if the step measures something
- [ ] Traceability row updated (from P0-04)
