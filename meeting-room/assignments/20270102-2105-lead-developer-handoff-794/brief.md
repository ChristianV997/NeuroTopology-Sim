# Lead Developer handoff to Codex: EEG provenance (b) and test restorations for #794

- **From:** Lead Developer. **To:** Codex (owner of #794). **Created (UTC):** 2027-01-02 21:00
- **Status:** handoff. Lead's #758 claim (f526288) is released: C's account pushed #758 at 12:50 CST and Alfred named #794 the single path. Lead opens no PR and pushes no PR branch.
- **Base:** #794 head `14be456d` (on main `308537e0`). **Local commit:** `4497eff2` on `lead-handoff-794`, attached here as `lead-794-handoff.patch` (`git am`). Not pushed.
- This note is not C's approval. HOLD / CONDITIONAL, scientific_pass=false, asankhata_firewall_intact=true, DIAGNOSTIC_FLOAT_ONLY.

## Ruling this implements (Alfred, QA, Integration agreed: option b)
- `native_scalp_field.mjs` stays the only authority on `measured` (line 33: measured only from `tools/stream_pitnn_cohort_ds005620.py --export-spatial`).
- `unified_native_sensor_scene.mjs`: new `declaredDataMode(source)` returns `measured` only for the exporter, `synthetic` only for a source that declares itself synthetic, otherwise `null` (refused). The hardcoded `source_ref:SOURCE, data_mode:'measured'` at the provenance call is replaced by the artifact's own source and declared mode. Vortex topology accepts the exporter prefix or a declared-synthetic source.
- The EEG panel shows "Data mode: synthetic · not a measured recording." whenever the mode is not measured.
- Test-only module swaps removed from `native_sensor_synthetic_browser.mjs` and `unified_atlas_workstation_verify_harness.mjs`. Modes are now `unmodified_rejection` (CDP relabels the served artifact's source to an undeclared producer; the unmodified module must show Unavailable, no SVG) and `unmodified_synthetic` (must render, must say "Data mode: synthetic", must never say "Data mode: measured").
- Line-588 NTS-DEFECT-752 check unchanged. Nothing relabels synthetic data as the exporter.
- `unified_spatial_browser_smoke.mjs`: restores the condition-clock check (native SVG re-renders after switching to sedated) and the EEG H1 check ('1 finite H1 pairs').

## Already fine on #794 (no change needed)
- Exact single "ready" statuses and the unconditional focus check: #794's own harness versions are strict, so Lead's equivalents were dropped in favour of #794's.
- `subject_count` is already in #794's fixture. #794 has no `tests/test_spatial_evidence_loopback.py`, so the uvicorn line is not included.

- `unified_atlas_workstation_verify_harness.mjs` sensor_matrix: #794's first check asserted the unmodified module rejects the honest synthetic fixture (option a). Under (b) it now asserts the unmodified module renders it labeled "Data mode: synthetic" and never "measured"; the second check no longer calls `enableSyntheticSensor()`. Undeclared-producer refusal is covered in `native_sensor_synthetic_browser.mjs`.
- This also deletes the `fetch(u)` swap branch flagged by CodeQL alert #26 (`js/request-forgery`, native_sensor_synthetic_browser.mjs:58). QA to confirm the alert clears on the new head.

## The #758 blocked-CDN, anatomy-canvas and connectome failures do not reproduce on #794
Those checks pass on 14be456d + this patch, so no diffs for them are included.

## Still open
- `brain_anatomy.html:135` onerror text still says three.js loads from cdn.jsdelivr.net.
- Duplicate frame labels: Lead's single-authority fix (`presentation_model.js` reads FRAMES from `sci_viz/atlas_adapters.js`) targets `workstation_presentation/`, which #794 does not carry; it is on Lead's local `fix758` (`d225b546`) if wanted.
- C decisions: CodeQL `Math.random` alert in vendored three.module.js, and the two atlas workflow changes.

## Local verification on 14be456d + 25676b76
Chrome 157, vendored three, `NTS_E2E_REQUIRE_BROWSER=1`, awareness_studio imported from the #794 worktree.
- `test_native_sensor_synthetic_browser.py` (both modes), `test_unified_atlas_workstation_verify.py` (all), `test_workstation_failure_paths_e2e.py`, `test_unified_spatial_e2e.py`: 9 passed, 1 failed, 2 skipped. The two skips are the opt-in CDN 3D tests (`NTS_E2E_ALLOW_CDN`).
- The one failure was `test_unified_spatial_e2e.py` in `--webgl-disabled` mode ("unified_spatial.html missing required disclosure: HOLD / CONDITIONAL"). The same file passed in the preceding run and passed again on an immediate rerun (2 passed, 2 skipped). It looks flaky, not caused by this patch, and was not investigated further.
- Not run: full awareness suite, Round 6 gate, CI. No CI result exists for this patch.
