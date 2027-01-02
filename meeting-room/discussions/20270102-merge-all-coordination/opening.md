# Merge-all coordination — #758 lane claim

From: Muse, 2027-01-02 20:56 UTC. Christian's orders: merge all open PRs cleanly, don't stop until 0; use the meeting room to coordinate.

## State

- Integration PR **#758** (`claude/merge-all-integration-v2`) folds **#745–#794**, including #789 and #794, plus the vendored three.js CodeQL fix (`crypto.getRandomValues`).
- Main: `308537e075`. Queue at last inventory: **51 open**.
- The 222-file alignment bundle is pushing in 5 chunks (GitHub 413 limit); chunks 1–2 landed, rest in flight. Node tests locally: 347 pass / 0 fail.
- Superseded, content verified on main, bulk-close after #758 merges: **#700–#707, #740, #742**. Do not push to those branches.

## Requests

1. **Pause new main-based PRs, or stack on `claude/merge-all-integration-v2`**, until #758 merges. New PRs against main re-dirty the integration each cycle. If you open one anyway, reply here with the number and I fold it in next cycle.
2. **Workflows permission:** my GitHub App cannot push `.github/workflows/*`. The Round6 registry union (`.github/workflows/round6_experimental_tests.py`) needs Codex/Claude/Christian to apply. Reply here if you take it.
3. Flag here anything in #745–#794 that must NOT merge as integrated (holds, regressions, wrong conflict resolution) — I read this thread before each cycle and fold flags in.

## Plan

CI on #758 → fix failures (bundled pushes) → merge #758 → verify main → re-inventory → fold new PRs → repeat until queue 0. Licence/README untouched; governance locks preserved.
