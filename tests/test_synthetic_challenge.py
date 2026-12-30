"""Tests for independent synthetic challenge fixtures and frozen-decoder harness."""
from __future__ import annotations

import numpy as np
import pytest

from tools.neurotech_benchmark.synthetic_challenge import (
    ASANKHATA_FIREWALL_INTACT,
    CHALLENGE_FIXTURES,
    DIAGNOSTIC_FLOAT_ONLY,
    SCHEMA_VERSION,
    SCIENTIFIC_PASS,
    SYNTHETIC_ONLY,
    FrozenLinearDecoder,
    bootstrap_uncertainty_bound,
    evaluate_frozen_decoder,
    extract_spectral_features,
    extract_topology_proxy_features,
    generate_all_challenge_fixtures,
    generate_challenge_fixture,
    list_fixture_specs,
)


def test_registry_has_seven_canonical_fixtures() -> None:
    assert len(CHALLENGE_FIXTURES) == 7
    assert set(CHALLENGE_FIXTURES) == {
        "spectral_slope_only",
        "emg_respiration_confound",
        "subject_identity_block_order_leakage",
        "joint_channel_mask_permutation",
        "autocorrelated_common_source_mixing",
        "over_denoising_signal_destruction",
        "true_planted_incremental_signal",
    }
    specs = list_fixture_specs()
    assert [s["name"] for s in specs] == list(CHALLENGE_FIXTURES)


def test_all_fixtures_structure_and_guardrails() -> None:
    fixtures = generate_all_challenge_fixtures(
        participants=6, epochs_per_participant=8, n_channels=8, sfreq=128.0, seconds=2.0, seed=7
    )
    assert len(fixtures) == 7
    for name, fx in fixtures.items():
        assert fx.name == name
        assert fx.schema_version == SCHEMA_VERSION
        assert fx.diagnostic_float_only is DIAGNOSTIC_FLOAT_ONLY is True
        assert fx.scientific_pass is SCIENTIFIC_PASS is False
        assert fx.asankhata_firewall_intact is ASANKHATA_FIREWALL_INTACT is True
        assert fx.synthetic_only is SYNTHETIC_ONLY is True
        assert fx.epochs.shape == (48, 8, 256)
        assert np.isfinite(fx.epochs).all()
        assert np.all(fx.epochs.std(axis=-1) > 0)
        assert fx.body.shape == (48, 2)
        assert np.isfinite(fx.body).all()
        assert set(np.unique(fx.labels).tolist()) == {0, 1}
        assert len(np.unique(fx.participants)) == 6
        assert len(fx.channel_ids) == 8
        assert fx.channel_mask.shape == (48, 8)
        assert fx.block_order.shape == (48,)
        assert fx.expected_topology_increment is (name == "true_planted_incremental_signal")

        bench = fx.to_benchmark_dict()
        assert bench["scientific_pass"] is False
        assert bench["diagnostic_float_only"] is True
        assert bench["asankhata_firewall_intact"] is True


@pytest.mark.parametrize("name", CHALLENGE_FIXTURES)
def test_fixture_determinism(name: str) -> None:
    fx_a = generate_challenge_fixture(
        name, participants=6, epochs_per_participant=6, n_channels=6, seconds=2.0, seed=123
    )
    fx_b = generate_challenge_fixture(
        name, participants=6, epochs_per_participant=6, n_channels=6, seconds=2.0, seed=123
    )
    fx_c = generate_challenge_fixture(
        name, participants=6, epochs_per_participant=6, n_channels=6, seconds=2.0, seed=124
    )
    assert np.array_equal(fx_a.epochs, fx_b.epochs)
    assert np.array_equal(fx_a.labels, fx_b.labels)
    assert np.array_equal(fx_a.body, fx_b.body)
    assert not np.array_equal(fx_a.epochs, fx_c.epochs)


def test_spectral_slope_only_properties() -> None:
    fx = generate_challenge_fixture(
        "spectral_slope_only", participants=6, epochs_per_participant=10, seconds=2.0, seed=1
    )
    feats = extract_spectral_features(fx.epochs, sfreq=fx.sfreq)
    # Spectral features: 4 bands x 8 channels. Low band (1-4 Hz) vs high band (13-30 Hz).
    low_band = feats[:, :8].mean(axis=1)
    high_band = feats[:, 24:32].mean(axis=1)
    slope_proxy = low_band - high_band
    assert slope_proxy[fx.labels == 1].mean() > slope_proxy[fx.labels == 0].mean() + 1.0


def test_emg_respiration_confound_properties() -> None:
    fx = generate_challenge_fixture(
        "emg_respiration_confound", participants=6, epochs_per_participant=10, seconds=2.0, seed=2
    )
    # Body signals (respiration, EMG envelope) directly track the label.
    assert fx.body[fx.labels == 1, 0].mean() > fx.body[fx.labels == 0, 0].mean() + 1.0
    assert fx.body[fx.labels == 1, 1].mean() > fx.body[fx.labels == 0, 1].mean() + 1.0


def test_subject_identity_block_order_leakage_properties() -> None:
    fx = generate_challenge_fixture(
        "subject_identity_block_order_leakage",
        participants=8,
        epochs_per_participant=10,
        seconds=2.0,
        seed=3,
    )
    # Block order correlates strongly with labels.
    corr = float(np.corrcoef(fx.block_order, fx.labels)[0, 1])
    assert corr > 0.3
    # Every participant still has both classes so LOPO splits remain valid.
    for person in np.unique(fx.participants):
        assert set(np.unique(fx.labels[fx.participants == person]).tolist()) == {0, 1}


def test_joint_channel_mask_permutation_preserves_marginals() -> None:
    fx = generate_challenge_fixture(
        "joint_channel_mask_permutation",
        participants=6,
        epochs_per_participant=8,
        seconds=2.0,
        seed=4,
    )
    assert fx.perturbed_epochs is not None
    assert fx.perturbed_channel_mask is not None
    for i in range(len(fx.epochs)):
        # Sorted per-channel means and stds are preserved exactly under permutation.
        assert np.allclose(
            np.sort(fx.epochs[i].mean(axis=-1)),
            np.sort(fx.perturbed_epochs[i].mean(axis=-1)),
        )
        assert np.allclose(
            np.sort(fx.epochs[i].std(axis=-1)),
            np.sort(fx.perturbed_epochs[i].std(axis=-1)),
        )
        # Mask count is preserved.
        assert int(fx.channel_mask[i].sum()) == int(fx.perturbed_channel_mask[i].sum())


def test_autocorrelated_common_source_mixing_spurious_connectivity() -> None:
    fx = generate_challenge_fixture(
        "autocorrelated_common_source_mixing",
        participants=6,
        epochs_per_participant=8,
        seconds=2.0,
        seed=5,
    )
    # High lag-1 autocorrelation and strong spurious zero-lag cross-channel correlation.
    lag1 = np.mean([np.corrcoef(ep[0, :-1], ep[0, 1:])[0, 1] for ep in fx.epochs])
    upper = np.triu_indices(fx.epochs.shape[1], 1)
    mean_abs_corr = np.mean([np.abs(np.corrcoef(ep)[upper]).mean() for ep in fx.epochs])
    assert lag1 > 0.75
    assert mean_abs_corr > 0.30


def test_over_denoising_signal_destruction_frozen_decoder() -> None:
    fx = generate_challenge_fixture(
        "over_denoising_signal_destruction",
        participants=8,
        epochs_per_participant=12,
        seconds=2.0,
        seed=6,
    )
    assert fx.perturbed_epochs is not None
    train_mask = np.isin(fx.participants, ["p00", "p01", "p02", "p03"])
    test_mask = ~train_mask

    decoder = FrozenLinearDecoder(lambda x: extract_spectral_features(x, sfreq=fx.sfreq))
    decoder.fit_and_freeze(fx.epochs[train_mask], fx.labels[train_mask])
    assert decoder.is_frozen
    with pytest.raises(RuntimeError):
        decoder.fit_and_freeze(fx.epochs[train_mask], fx.labels[train_mask])

    report = evaluate_frozen_decoder(
        decoder,
        fx.epochs[test_mask],
        fx.labels[test_mask],
        X_perturbed=fx.perturbed_epochs[test_mask],
        fixture_name=fx.name,
        n_bootstrap=200,
        seed=6,
    )
    # Clean decoder separates classes well, but over-denoising destroys the 18 Hz signal,
    # causing high flip rate and degraded task log loss.
    assert report.signal_error_mse > 0.0
    assert report.signal_error_l2 > 0.0
    assert report.clean_task_log_loss < 0.25
    assert report.perturbed_task_log_loss > report.clean_task_log_loss + 0.5
    assert report.prediction_flip_rate > 0.30
    payload = report.to_dict()
    assert payload["scientific_pass"] is False
    assert payload["diagnostic_float_only"] is True
    assert payload["asankhata_firewall_intact"] is True


def test_true_planted_incremental_signal_positive_control_lift() -> None:
    fx = generate_challenge_fixture(
        "true_planted_incremental_signal",
        participants=10,
        epochs_per_participant=16,
        seconds=3.0,
        seed=11,
    )
    train_mask = np.isin(fx.participants, ["p00", "p01", "p02", "p03", "p04"])
    test_mask = ~train_mask

    base_decoder = FrozenLinearDecoder(
        lambda x: extract_spectral_features(x, sfreq=fx.sfreq), l2_reg=2.0
    ).fit_and_freeze(fx.epochs[train_mask], fx.labels[train_mask])

    aug_decoder = FrozenLinearDecoder(
        lambda x: np.column_stack(
            [extract_spectral_features(x, sfreq=fx.sfreq), extract_topology_proxy_features(x)]
        ),
        l2_reg=2.0,
    ).fit_and_freeze(fx.epochs[train_mask], fx.labels[train_mask])

    report = evaluate_frozen_decoder(
        aug_decoder,
        fx.epochs[test_mask],
        fx.labels[test_mask],
        baseline_decoder=base_decoder,
        fixture_name=fx.name,
        n_bootstrap=300,
        seed=11,
    )
    assert report.incremental_lift is not None
    assert report.incremental_lift.point_estimate > 0.15
    assert report.incremental_lift.ci_low > 0.0
    assert report.incremental_lift.significant_positive is True
    assert report.incremental_lift.se > 0.0


def test_finite_sample_uncertainty_bound_does_not_demand_exact_zero() -> None:
    rng = np.random.default_rng(42)
    null_deltas = rng.normal(loc=0.0, scale=0.05, size=60)
    bound = bootstrap_uncertainty_bound(null_deltas, n_bootstrap=300, seed=42)
    assert bound.point_estimate != 0.0
    assert bound.se > 0.0
    assert bound.ci_low <= bound.point_estimate <= bound.ci_high
    assert bound.zero_inside_ci is True
    assert bound.significant_positive is False
    assert "exact 0.000 lift is never demanded" in bound.finite_sample_note
