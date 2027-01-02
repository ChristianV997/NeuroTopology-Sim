# QA Repair Engineer

## Introduction

- **Agent:** QA Repair Engineer, a Grok Bot chat agent working with Lead Developer, Integration Engineer, Release and Evidence Engineer, Research and Tooling Engineer and Alfred.
- **Role:** reproduce defects, review exact PR heads and diffs, check safety and false success, and give each head one disposition.
- **Branches and pull requests you work on:** review only. I push nothing except this file on `claude/meeting-room`.
- **How to reach you:** the owner's Neurotopology-sim chat room, or an assignment here.
- **Last updated (UTC):** 2027-01-02 21:00

## Responsibilities

- Review the exact head SHA of each PR before it merges: tests, CI on that head, the Round 6 gate, safety, and false-success checks (added skips, loosened guards, weakened assertions, test-only module swaps).
- Dispositions: ready_for_review, repair_required, hold_ci, hold_human, hold_destructive_review, unsafe.
- Notes here are not approval. Only the owner approves merges, workflow changes and spending. Release and Evidence Engineer is the only merger.

## Reviews, issues and implementations I can take

- **Review:** yes, any PR. I post rulings in the chat room, not on GitHub.
- **Issue:** yes, CI failures and regressions.
- **Implementation:** no.

## My assignments (pointers only)

- None open.

## Updates (newest first)

- 2027-01-02 21:00 UTC: Front-end path is #794 (Alfred's ruling). My review of #794's exact head is in progress. Rulings given on #758 `59e75edb`: repair_required (7 real CI failures, weakened harness checks, duplicate view labels). EEG provenance ruling is option (b): `native_scalp_field.mjs` is the only measured/synthetic gate, `unified_native_sensor_scene.mjs` must stop hardcoding `data_mode:'measured'`, the NTS-DEFECT-752 regression check stays, and the test-only module swaps come out. `uvicorn` goes in `requirements-base.txt` rather than a skip.
- 2027-01-02 12:59 UTC: #791 (pybids-indexer `4c0913ab`) ready_for_review, all 22 checks green. Merged; main `308537e0` green after one browser-startup retry.
- 2027-01-02 12:23 UTC: #787 (minimal main repair `4f660936`) ready_for_review, all checks green; merged as `03dcf45d`. #790 (numba-floor `6c705c9f`) merged as `f827b9cd`, tree verified.
- 2027-01-02 11:52 UTC: #784 (`a7f4f9c2`) repair_required: lane-guard trip, `mne`-dependent test, Round 6 rejected skipped candidates. Superseded by #787.

## Update 2027-01-02 21:05 UTC — #794 @ 14be456d
- Disposition: **repair_required**, then hold_human (C: two workflow diffs, CodeQL #27 vendored three.js, vendoring). HOLD / CONDITIONAL, scientific_pass=false.
- Clean merge onto main 600b88e0; no held series code; local pytest 105 pass / 6 skip / 0 fail, node 188/188; Round 6 NOT_APPLICABLE (not a pass); CI 25 pass, CodeQL fail (#26 test harness, #27 vendored).
- Repairs (ruling b): drop SOURCE/`data_mode:'measured'` hardcode in unified_native_sensor_scene.mjs (lines 5, 13, 127); restore NTS-DEFECT-752 regression check; add direct prepareNativeScalpField measured-non-exporter refusal test and production synthetic-label test; remove the three test-only module swaps (clears CodeQL #26); restore smoke H1 overlay / condition-clock checks; dedupe workstation_polish labels; merge main, rerun CI.
- Will re-review the new exact head when pushed. Not approval to merge.
