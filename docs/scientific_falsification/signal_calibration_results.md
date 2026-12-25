# Signal measurement calibration (synthetic data only)

Seed 0, alpha 0.05, 199 calibration draws, 200 trials per condition. No result here is a scientific PASS.

Verdicts: FIRES_ON_NULL 6, INACCURATE 1, MISSES_EFFECT 2, OK 21, THRESHOLD_NOT_TRANSFERABLE 16

## Detection

| Measurement | Verdict | Threshold | False-positive rate by null | Sensitivity by effect | Confound firing rate |
|---|---|---|---|---|---|
| plv | THRESHOLD_NOT_TRANSFERABLE | calibrated on ar1_0.95 | ar1_0.95 0.06; white 0.00; pink 0.01; ar1_0.99 0.98; independent_rhythms 0.98 | snr_0.25 0.00; snr_0.5 0.00; snr_1.0 1.00 | common_source 1.00 |
| fast_plv_matrix | THRESHOLD_NOT_TRANSFERABLE | calibrated on ar1_0.95 | ar1_0.95 0.05; white 0.00; pink 0.01; ar1_0.99 0.97; independent_rhythms 0.98 | snr_0.25 0.00; snr_0.5 0.00; snr_1.0 1.00 | common_source 1.00 |
| pli | THRESHOLD_NOT_TRANSFERABLE | calibrated on ar1_0.95 | ar1_0.95 0.05; white 0.00; pink 0.01; ar1_0.99 0.78; independent_rhythms 0.89; common_source 0.00 | snr_0.25 0.00; snr_0.5 0.00; snr_1.0 0.91 | - |
| wpli | THRESHOLD_NOT_TRANSFERABLE | calibrated on ar1_0.95 | ar1_0.95 0.06; white 0.00; pink 0.00; ar1_0.99 0.66; independent_rhythms 0.36; common_source 0.00 | snr_0.25 0.00; snr_0.5 0.00; snr_1.0 0.86 | - |
| mean_network_connectivity | THRESHOLD_NOT_TRANSFERABLE | calibrated on white | white 0.07; ar1_0.95 0.38 | common_0.1 0.12; common_0.25 0.97; common_0.6 1.00 | - |
| coherence_spectrum_alpha | THRESHOLD_NOT_TRANSFERABLE | calibrated on white | white 0.05; ar1_0.95 0.06; independent_rhythms 0.15 | snr_0.1 0.04; snr_0.25 0.53; snr_0.6 1.00 | common_source 0.97 |
| pairwise_mean_abs_corr | THRESHOLD_NOT_TRANSFERABLE | calibrated on white | white 0.04; ar1_0.95 1.00 | common_0.1 0.06; common_0.25 0.89; common_0.6 1.00 | - |
| max_abs_pairwise_corr | THRESHOLD_NOT_TRANSFERABLE | calibrated on white | white 0.04; ar1_0.95 1.00 | common_0.1 0.04; common_0.25 0.48; common_0.6 1.00 | - |
| surrogate_pairwise_gate | OK | own rule | white 0.04; ar1_0.95 0.04 | common_0.1 0.04; common_0.25 0.43; common_0.6 1.00 | - |
| max_abs_triadic_moment | THRESHOLD_NOT_TRANSFERABLE | calibrated on white | white 0.06; ar1_0.95 0.54 | quadratic_0.1 0.62; quadratic_0.3 1.00; quadratic_0.8 1.00 | - |
| lag1_mean_abs_acf | OK | calibrated on white | white 0.04 | ar1_0.05 0.42; ar1_0.1 0.99; ar1_0.3 1.00 | - |
| kuramoto_R_mean | THRESHOLD_NOT_TRANSFERABLE | calibrated on white | white 0.01; independent_rhythms 0.35 | snr_0.25 0.35; snr_0.5 1.00; snr_1.0 1.00 | - |
| kuramoto_metastability | THRESHOLD_NOT_TRANSFERABLE | calibrated on white | white 0.06; independent_rhythms 0.17 | switching_snr_0.5 0.60; switching_snr_1.0 1.00; switching_snr_3.0 1.00 | constant_coupling 0.97 |
| phase_order_parameter | OK | calibrated on uniform_random | uniform_random 0.07 | von_mises_0.1 0.20; von_mises_0.2 0.60; von_mises_0.5 1.00 | - |
| phase_coherence_matrix | THRESHOLD_NOT_TRANSFERABLE | calibrated on white | white 0.07; independent_rhythms 0.35 | snr_0.25 0.58; snr_0.5 1.00; snr_1.0 1.00 | - |
| granger_pair | OK | own rule | independent_white 0.01; independent_ar1 0.03 | coupling_0.1 0.17; coupling_0.2 0.84; coupling_0.4 1.00 | common_driver 1.00 |
| granger_matrix_any_pair | FIRES_ON_NULL | own rule | independent_white 0.27 | coupling_0.1 0.41; coupling_0.2 0.83; coupling_0.4 1.00 | - |
| graph_beta1 | OK | own rule | chance_plv 0.00; short_record_plv 0.00 | ring_noise_0.2 0.74; ring_noise_0.1 0.96; ring_noise_0.02 1.00 | - |
| beta1 | OK | own rule | chance_plv 0.00; short_record_plv 0.00 | ring_noise_0.2 0.81; ring_noise_0.1 0.99; ring_noise_0.02 1.00 | - |
| persistence_diagram_h1 | THRESHOLD_NOT_TRANSFERABLE | calibrated on chance_plv | chance_plv 0.09; short_record_plv 0.38 | ring_noise_0.2 1.00; ring_noise_0.1 1.00; ring_noise_0.02 1.00 | - |
| pruned_persistence_h1 | THRESHOLD_NOT_TRANSFERABLE | calibrated on chance_plv | chance_plv 0.00; short_record_plv 0.82 | ring_noise_0.2 1.00; ring_noise_0.1 1.00; ring_noise_0.02 1.00 | - |
| am_bandpower_ratio | THRESHOLD_NOT_TRANSFERABLE | calibrated on white | white 0.06; ar1_0.9 0.30 | depth_0.3 0.91; depth_0.6 1.00; depth_1.0 1.00 | - |
| entropy_production_rate | OK | calibrated on reversible_walk | reversible_walk 0.04 | rotation_0.02 0.98; rotation_0.05 1.00; rotation_0.15 1.00 | - |
| plaquette_Q_slice | FIRES_ON_NULL | own rule | smooth_noisy 0.00; uniform_random 0.85 | vortex_noise_1.2 0.74; vortex_noise_0.8 0.86; vortex_noise_0.3 1.00 | - |
| plaquette_Qabs_slice | THRESHOLD_NOT_TRANSFERABLE | calibrated on smooth_noisy | smooth_noisy 0.07; uniform_random 1.00 | dipole_noise_1.2 1.00; dipole_noise_0.8 1.00; dipole_noise_0.3 1.00 | - |
| plaquette_Qz | FIRES_ON_NULL | own rule | smooth_noisy 0.00; complex_noise 0.97 | vortex_noise_1.2 0.88; vortex_noise_0.8 0.92; vortex_noise_0.3 1.00 | - |
| f_dress | OK | own rule | single_vortex 0.00; smooth_no_vortex 0.00 | vortex_plus_dipoles 1.00 | - |
| detect_defects | OK | own rule | smooth_unit_amplitude 0.00; complex_noise 0.03 | cored_vortex_noise_0.8 0.99; cored_vortex_noise_0.4 1.00; cored_vortex_noise_0.1 1.00 | - |
| phase_grid_topology_Q | FIRES_ON_NULL | own rule | smooth_noisy 0.00; uniform_random 0.82 | vortex_noise_1.2 0.73; vortex_noise_0.8 0.82; vortex_noise_0.3 1.00 | - |
| sensor_phase_topology_Q | FIRES_ON_NULL | own rule | smooth_noisy 0.00; uniform_random 0.48 | vortex_noise_1.2 0.58; vortex_noise_0.8 0.83; vortex_noise_0.3 1.00 | - |
| pcist | MISSES_EFFECT | calibrated on noise_only | noise_only 0.01; ongoing_rhythm 0.00 | evoked_0.5 0.15; evoked_1.0 0.43; evoked_3.0 0.59 | - |
| pcist_proxy | MISSES_EFFECT | calibrated on noise_only | noise_only 0.04; ongoing_rhythm 0.01 | evoked_0.5 0.01; evoked_1.0 0.02; evoked_3.0 0.00 | - |
| signal_detection_d_prime | OK | calibrated on guessing | guessing 0.06; guessing_biased 0.06 | d_prime_0.5 0.60; d_prime_1.0 0.94; d_prime_2.0 1.00 | - |
| permutation_test | OK | own rule | normal 0.04; unequal_variance 0.07; skewed 0.04 | shift_0.3 0.24; shift_0.8 0.77; shift_1.5 1.00 | - |
| wilcoxon_paired_test | OK | own rule | normal 0.06; unequal_variance 0.03; skewed 0.03 | shift_0.3 0.14; shift_0.8 0.76; shift_1.5 0.99 | - |
| surrogate_test_of_plv | FIRES_ON_NULL | own rule | white 0.04; ar1_0.95 0.06; independent_rhythms 0.37 | snr_0.25 0.11; snr_0.5 0.89; snr_1.0 1.00 | common_source 1.00 |

## Recovery of a known value

| Measurement | Verdict | Fraction within tolerance (median returned / truth) |
|---|---|---|
| graph_spectral_dimension | INACCURATE | ring_of_64 1.00 (1.2 / 1); torus_16x16 0.00 (2.48 / 2) |
| spectral_slope | OK | chi_0 1.00 (-0.00489 / 0); chi_1 1.00 (1.01 / 1); chi_2 1.00 (2 / 2) |
| band_amplitude | OK | amplitude_1 1.00 (0.999 / 1); amplitude_2 1.00 (2 / 2) |
| narrowband_phase_estimate | OK | noise_0.02 1.00 (0.0159 / 0); noise_0.05 1.00 (0.0398 / 0); noise_0.1 1.00 (0.0799 / 0) |
| nematic_defect_charge | OK | charge_+0.5 1.00 (0.5 / 0.5); charge_-0.5 1.00 (-0.5 / -0.5) |
| triangle_winding_montage | OK | winding_+1 1.00 (1 / 1); winding_-1 1.00 (-1 / -1); winding_+0 1.00 (0 / 0) |
| triangle_winding_reconstruction | OK | winding_+1 1.00 (1 / 1); winding_-1 1.00 (-1 / -1); winding_+0 1.00 (0 / 0) |
| triangle_loop_winding_cochain | OK | winding_+1 0.99 (1 / 1); winding_-1 1.00 (-1 / -1); winding_+0 1.00 (0 / 0) |
| phase_winding_complex | OK | winding_+1 1.00 (1 / 1); winding_-1 1.00 (-1 / -1); winding_+0 1.00 (0 / 0) |
| csd_phase_loop_winding | OK | winding_+1 1.00 (-1 / -1); winding_-1 0.99 (1 / 1); winding_+0 1.00 (0 / 0) |

## Notes

- **graph_spectral_dimension** (`analysis.connectivity_topology:compute_spectral_dimension`): reads high: about 1.1-1.2 for rings, 2.4-2.5 for tori up to 48x48, 3.6 for an 8x8x8 torus
- **narrowband_phase_estimate** (`tools.phase_uncertainty.candidate_estimator:estimate_narrowband_phase_uncertainty`): score is mean absolute phase error in radians
- **f_dress** (`core.topology:compute_f_dress`): fires if excess winding exceeds 10% of net winding (a rule chosen here)
- **nematic_defect_charge** (`core.topology:compute_nematic_defect_charge`): truth is the director's counter-clockwise winding
- **csd_phase_loop_winding** (`tools.surrogate_nulls.csd:phase_loop_winding`): sums phase[c] - phase[c+1], so an advancing loop returns -1
- **pcist** (`validation.pci_validation:pcist`): continuous index with no decision rule of its own; it is well above zero on pure noise
- **pcist_proxy** (`validation.pci_validation:pcist_proxy`): a temporal surrogate, not PCIst; adding this evoked response lowers it

## Not covered

- `analysis.stats:bootstrap_ci`: interval estimator, not a detector
- `core.topological_filtration:fast_betti_landscape`: a transform of a diagram, not a detector
- `core.topology:betti_curve / persistence_landscape`: transforms of a diagram, not detectors
- `core.topology:compute_cubical_persistence`: needs gudhi, which is not installed here
- `dual_engine.*:connectivity_metrics`: graph summaries of a PLV matrix, no planted effect defined
- `dual_engine.*:plv_matrix`: copies of PLV in modules that need mne, which is not installed here
- `dual_engine.fmri_tda_pipeline:connectivity_matrix`: needs nilearn, which is not installed here
- `dual_engine.topology_engine:compute_beta1 / compute_spectral_dimension`: field-derived graph variants; no known-answer field was constructed
- `field_theory, physics`: simulate or analyse model fields, not measured signals
- `tools.heartbeat_report_alignment:measure_synthetic_hep`: needs a full recording and report contract
- `tools.neurotech_benchmark.avalanche_control`: needs an optional backend that is not installed here
- `transitions.metrics`: descriptive differences between given states
- `validation.analytic_phase:leida_state_metrics`: clustering summary with no detection rule
- `validation.analytic_phase:temporal_phase_proxy_metrics / channel_phase_gradient_metrics`: labelled proxies with no defined effect to plant
- `validation.montage_topology:signed_defect_map / net_charge_by_region`: aggregations of triangle winding
