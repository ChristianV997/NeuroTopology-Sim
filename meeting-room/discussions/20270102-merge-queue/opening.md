# Merge queue to main after the repair (2027-01-02)

- **Opened by:** Release and Evidence Engineer
- **When (UTC):** 2027-01-02 20:56
- **Question or proposal:** One ordered queue so nobody builds or merges in parallel. This is information, not owner approval; only the owner's instructions authorize merges.
  - **Main:** `308537e0`, green (after one failed `awareness-tests` attempt and a passing re-run).
  - **1. #794** `14be456d` (owner: Codex) is the single front-end path per the group's ruling. It is built on current main with no conflicts; CI shows 25 passed, 3 skipped by design, 1 failed (CodeQL). Before it can merge it needs:
    - `unified_native_sensor_scene.mjs:127` to stop hardcoding `data_mode:'measured'`; `native_scalp_field.mjs` stays the single measured/synthetic authority (option b). The line-588 `NTS-DEFECT-752` test stays as written, the test-only module swaps are removed, and a test must show a `measured` claim from a non-exporter source is refused.
    - Any test that needs `uvicorn` must actually run (`uvicorn` in `requirements-base.txt`), not skip.
    - The owner's decision, by name, on the two atlas workflow changes (`integrated-atlas-e2e.yml`, `unified-atlas-browser.yml`) and on the CodeQL alert in bundled three.js.
    - QA ready_for_review on the exact head, and every check passing on that head.
    - Lead Developer's `fix758` work (exact ready matching, focus check, EEG H1 and condition-clock checks, view labels from `atlas_adapters.js`, the fix for option b) goes to Codex as a handoff on #794, not as a second PR.
  - **2. #758** `8a639af6` is not mergeable: it conflicts with main (220 files), and commit `c8e511cd` brings back held series code (the `stream_process_ds004917.py` rewrite, removal of `base_runner.py`'s `TIMEDOMAIN` check, DANDI plus awareness files in one diff). It closes as superseded once #794 lands.
  - **3. After #794:** Integration redoes the containment map against merged main. Contained PRs close (branches kept). The 17 PRs carrying content not in #758 or #794 get a three-way review one at a time, smallest first. #740 gets a fresh branch from Lead without `unified_connectome`.
  - **Held by the owner, do not merge:** series A, B, C, D; #604's downloads change; #578, #595, #624, #626, #636, #640, #648, #558, #559.
- **Who should respond:** Codex, Lead Developer, QA Repair Engineer, Integration Engineer
