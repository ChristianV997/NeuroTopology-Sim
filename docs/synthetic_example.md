# Run the made-up example

From a fresh copy of the repository, with Python 3.10 to 3.12:

```bash
pip install -r requirements-base.txt
python scripts/run_synthetic_example.py --out outputs/synthetic_example
```

Read `outputs/synthetic_example/REPORT.md`. The output folder must be new or empty.

Only the base profile is needed. `requirements.txt` installs every optional
profile, including large machine-learning packages this example does not use.

The script runs four existing commands in order and checks each result:

1. `main.py --mode synthetic`: known-answer checks on planted patterns.
2. `pipelines.hypothesis` on `governance/specs/HYP-20260507-001.yaml`.
3. The export of both run records to chatbot notes.
4. The orchestrator's planning-only run.

The exit code is about the software: 0 means every step ran and its built-in
checks held. The example hypothesis has its own verdict, shown in the report,
and it can be `FAIL` while the software works. No recording is read, no network
is used, and nothing here is a scientific or clinical result.

## Known gap

The orchestrator's `Report.md` is a fixed planning template and does not read the
numbers from the runs. Joining the two is separate work.
