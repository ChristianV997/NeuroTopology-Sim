# Synthetic research workflow runbook

Use only synthetic epochs for this integration check. The workflow wraps the
existing matched benchmark; it does not authorize access to recordings or
weights. All outputs remain descriptive under HOLD / CONDITIONAL,
scientific_pass=false. No inference about experience or attainment follows.

## Preconditions

Use the repository's approved test environment with its existing numerical and
benchmark dependencies. Do not install optional backends or obtain datasets as
part of this check. Run from the repository root after the runner and its
dependencies have been integrated.

## Check

```powershell
python -m tools.research_workflow doctor
python -m tools.research_workflow demo
```

`doctor` reports import discovery only. `demo` exercises synthetic matched
baselines and exits 3 if required dependencies are missing. Neither command
downloads recordings or weights. See `docs/unified_research_workflow.md` for
the full integration and optional-backend checks.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
python -B -m unittest discover -s tests/research_workflow_e2e -p 'test_*.py' -v
```

The fixture uses seeded synthetic epochs, two participant-disjoint folds and
explicit channel, reference, unit and sampling declarations. The test checks
that malformed inputs and overlapping folds are rejected. A missing optional
backend or dependency is a blocker for the corresponding real-backend test;
never substitute fabricated scores.

## Review

Inspect the matched result, provenance and governance fields. The declarations
do not authenticate source identity or pretraining independence. Check
participant grouping and training-only fitting before interpreting any
comparison. Keep optional rival results separate from the required baselines.
Record the exact revision, environment and test command with any run receipt.
