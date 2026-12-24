# Offline behavioral measurement

Synthetic, standard-library utilities only. These functions do not infer experience,
clinical status, or attainment. They do not read datasets or perform network access.

- `signal_detection` estimates equal-variance yes/no SDT d′ and criterion
  among valid responses. Log-linear correction adds 0.5 to each cell, including
  non-extreme rates. The estimate therefore depends on both class denominators,
  even when raw hit and false-alarm rates match. With one miss in one target
  trial and nine correct rejections, both raw rates are zero, but corrected d′
  is about 0.9704. Counts remain available so sparse unequal classes are visible.
  Without
  correction, extreme rates return no estimate. Missing classes also return no
  estimate. Omissions and invalid responses are counted separately.
- `confidence_summary` expects probabilities of correctness. Brier score is
  a proper scoring rule combining calibration and resolution, not pure
  calibration. Mean confidence and accuracy permit a coarse calibration check.
  Type-2 AUC measures discrimination of correct from incorrect responses and
  is undefined without both classes. It is not meta-d′.
- `report_contrast` compares a bounded outcome measured in both report-request
  arms. Bounds allow all missing outcomes anywhere in [0,1]. These are
  identification bounds, not sampling intervals. Assignment, clustering,
  timing, carryover and missingness must be handled in the study design.
  If a hypothetical outcome is undefined, do not use the bounds.

Run the known-answer tests from the repository root with
`python -m unittest tests.test_behavioral_measurement`.

No empirical validation or report-free d′ is implied. Report requests must be
randomized to support a causal interpretation. Preserve participant IDs and
assignment denominators for clustered inference outside these descriptive helpers.
