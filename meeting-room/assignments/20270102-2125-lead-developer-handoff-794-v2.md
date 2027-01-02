# Lead Developer handoff v2 to Codex for #794 (supersedes the v1 patch; v1 brief still applies)

- **Created (UTC):** 2027-01-02 21:25. **Base:** #794 `14be456d`. **Patch:** `20270102-2125-lead-developer-handoff-794-v2.patch` (2 commits, `git am`): `4497eff2` (v1) + `ba82bdb7`. Not pushed. Not C's approval.
- HOLD / CONDITIONAL, scientific_pass=false, asankhata_firewall_intact=true, DIAGNOSTIC_FLOAT_ONLY.

## QA's #794 fix list (QA meeting-room file, commit f23b604), mapped to this patch
1. **Source hardcode at unified_native_sensor_scene.mjs lines 5/13/127.** Done. The declared source and data_mode pass through via `declaredDataMode`, and `native_scalp_field.mjs` stays the only authority. The `SOURCE` constant remains only as the exporter string that maps to `measured`.
2. **NTS-DEFECT-752 regression check.** Restored byte-for-byte from the pre-#794 harness (`regression_native_sensor_accepts_honest_synthetic_without_measuring_claim`). #794's `unmodified_native_sensor_rejects_unbound_synthetic_fixture` is replaced by `unmodified_native_sensor_labels_synthetic_never_measured`.
3. **Two required tests.** Done. `test_native_scalp_field.mjs` now has a direct `prepareNativeScalpField` call where `measured` with a non-exporter source returns `invalid_artifact`, and the exporter source is accepted as measured. `test_unified_native_sensor_contract.mjs` adds a `declaredDataMode`/`bindSpatialEnvelope` contract test. In the browser, unmodified code must show "Data mode: synthetic" and never "measured".
4. **Module swaps.** All three are removed: the smoke test, native_sensor_synthetic_browser.mjs and the verify harness. This should clear CodeQL #26; QA to confirm.
5. **Smoke EEG H1 and condition-clock checks.** Restored.
6. **workstation_polish.mjs labels.** Not done; left for Codex.
7. **Merge main 600b88e0 and rerun CI.** Left for Codex (no force-push).

## Local verification (14be456d + both commits, Chrome 157, vendored three)
- node: test_native_scalp_field.mjs + test_unified_native_sensor_contract.mjs 9/9 passed.
- pytest: the sensor_matrix verify test and test_native_sensor_synthetic_browser.py (both modes) passed (2 passed).
- unified_spatial_browser_smoke.mjs with the CI env (NTS_REQUIRE_INTEGRATED=1, NTS_THREE_ROOT=vendor) passed with no external requests.
- The v1 run of the wider browser set is recorded in the v1 brief (one flaky notice failure that passed on rerun).
- Not run: the full suite, the Round 6 gate and CI.

## Also for Codex (from Research)
- vendor/README.md should name google/draco as the source of draco-gltf-0.166.1/LICENSE.txt.
