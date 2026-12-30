# One path from plan to result

```
pip install -r requirements-base.txt
python scripts/run_plan_to_result.py --out outputs/plan_to_result
```

Run it from a git checkout. It does this, in order:

1. Writes a planted input (`inputs/<run_id>/input.npz`) and its specification.
2. Builds the preflight plan for it and binds the plan to the exact command, commit, seed and package versions.
3. Hands both to `Orchestrator.run_registered`: preflight, bounded local execution with the in-process network guard on (see below), artifact checks, research ledger and release review.
4. The worker loads the input, runs `tools/neurotech_benchmark/topology_increment.py` on it and writes one `runs/<run_id>/RunRecord.json`.

`--scenario` picks the planted case (`topology`, `eeg_only`, `body_confound`, `null`), `--plan-only` checks the plan without running, and `--seed` changes the draw (default 42; 0 is refused by the preflight rubric, which reads it as unpinned).

## What it cannot do

It takes no input file. The worker rebuilds the planted data and refuses a file that differs, so a recording cannot be run this way. The record stays `HOLD`, `scientific_pass` false and `DIAGNOSTIC_FLOAT_ONLY`, and release is never authorized. The network refusal is a guard inside the worker's Python process against accidental use. It is not a sandbox. Code that sets out to reach the network still can: `_socket` and `socket.SocketType` still make raw sockets, a child process the worker starts is not guarded, and name lookups through `socket.getaddrinfo` are not blocked. Creating an `asyncio` event loop fails under the guard, so asyncio workloads cannot run in this mode. The record's `network_disabled` flag means only that this guard was on. The planted answer labels the synthetic generator, not an inferential result. The v2 workload records the actual and expected inferential verdict (ABSTAIN), null p-values and descriptive gains. The software check cannot establish independent topological information or evidence about awareness.

`Orchestrator.run(dry_run=False)` is unchanged: its template plans have no registered workload, so its execute step still reports `NOT_IMPLEMENTED`. Real data needs its own loader, workload and locked plan.
