"""Explicit offline bridges to existing NTS audit lanes.

These are separate estimands: no composite score or automatic promotion.
"""
from dataclasses import asdict
from pathlib import Path

import numpy as np


def run_local_bids(bids_root, dataset_id, *, authorize_local_data=False,
                   n_folds=5, seed=0, **options):
    """Delegate registered local BIDS ingestion and matched splits to NTS.

    Authorization is a caller declaration, not a license or identity audit.
    No acquisition or model download is initiated.
    """
    if authorize_local_data is not True:
        raise ValueError("explicit local recording authorization required")
    if not Path(bids_root).is_dir():
        raise ValueError("existing local BIDS directory required")
    from tools.neurotech_benchmark.bids_matched import run
    return run(str(bids_root), dataset_id, n_folds=n_folds, seed=seed, **options)


def extract_local_physiology(recording, units, *, authorize_local_data=False, window_s=30.0):
    """Delegate local physiology extraction; never fetch a recording."""
    if authorize_local_data is not True:
        raise ValueError("explicit local recording authorization required")
    if not Path(recording).is_file():
        raise ValueError("existing local recording required")
    from tools.neurotech_benchmark.body_features import extract
    return extract(recording, units, window_s)


def join_physiology(pairs):
    """Join supplied in-memory NTS recording pairs without shared body rows."""
    from tools.neurotech_benchmark.body_join import join
    return join(pairs, allow_shared_rows=False)


def run_spd_fold(train_cov, train_labels, train_people, test_cov, test_labels,
                 test_people, *, edges):
    from tools.spd_matched_benchmark.benchmark import compare_fold
    return compare_fold(train_cov, train_labels, train_people, test_cov, test_labels,
                        test_people, edges=edges)


def run_spd_site_transfer(epochs, labels, participants, sites, *, channel_ids,
                          reference, unit, shrinkage, edges):
    from tools.spd_site_transfer import compare_epoch_site_holdout
    return compare_epoch_site_holdout(epochs, labels, participants, sites,
                                     channel_ids=channel_ids, reference=reference,
                                     unit=unit, shrinkage=shrinkage, edges=edges)


def audit_spd_decisions(train_cov, train_labels, train_people, measured, reconstructed,
                        labels, people, *, decoder_id, channel_ids, reference,
                        covariance_units, measured_channel_ids, reconstructed_channel_ids,
                        measured_row_ids, reconstructed_row_ids,
                        reconstruction_id, kind="log_euclidean", edges=()):
    from tools.spd_decision_preservation import fit_decoder, audit
    decoder = fit_decoder(train_cov, train_labels, train_people, decoder_id=decoder_id,
                          channel_ids=channel_ids, reference=reference,
                          covariance_units=covariance_units, kind=kind, edges=edges)
    return audit(decoder, measured, reconstructed, labels, people,
                 measured_channel_ids=measured_channel_ids, reconstructed_channel_ids=reconstructed_channel_ids,
                 measured_row_ids=measured_row_ids, reconstructed_row_ids=reconstructed_row_ids,
                 reference=reference, covariance_units=covariance_units,
                 reconstruction_id=reconstruction_id)


def audit_reconstruction(measured, reconstructed, **declarations):
    from tools.neurotech_benchmark.zuna_sample_reconstruction import audit_zuna_sample_reconstruction
    return asdict(audit_zuna_sample_reconstruction(measured, reconstructed, **declarations))


def audit_waveform_decisions(train, train_labels, train_people, measured, reconstructed,
                             labels, people, *, training_bindings, evaluation_bindings,
                             decoder_id, channel_ids, measured_channel_ids, reconstructed_channel_ids, reference, units, sfreq_hz,
                             measured_mask, masked_mask, provenance):
    """Use a frozen NTS decoder on held-out waveform pairs.

    Independent row bindings are required for every input; matching declarations
    do not authenticate upstream records.
    """
    from tools.reconstruction_decision_audit import fit_bound_centroid, audit_decisions
    decoder = fit_bound_centroid(
        train, train_labels, train_people, signal_row_ids=training_bindings["signal"],
        label_row_ids=training_bindings["label"], participant_row_ids=training_bindings["participant"],
        decoder_id=decoder_id, channel_ids=channel_ids, reference=reference,
        units=units, sfreq_hz=sfreq_hz)
    b = evaluation_bindings
    return asdict(audit_decisions(
        decoder, measured, reconstructed, labels, people,
        measured_mask=measured_mask, masked_mask=masked_mask,
        measured_channel_ids=measured_channel_ids, reconstruction_channel_ids=reconstructed_channel_ids,
        measured_row_ids=b["measured"], reconstruction_row_ids=b["reconstruction"],
        label_row_ids=b["label"], participant_row_ids=b["participant"],
        measured_mask_row_ids=b["measured_mask"], masked_mask_row_ids=b["masked_mask"],
        reference=reference, units=units, sfreq_hz=sfreq_hz, provenance=provenance))


def score_sleep(reference, prediction, **declarations):
    from tools.neurotech_benchmark.sleep_scoring import score_sleep_stages
    return asdict(score_sleep_stages(reference, prediction, **declarations))


def predict_sleep_local(raw, *, authorize_local_data=False, trusted_model=False,
                        expected_model_sha256=None, **options):
    if authorize_local_data is not True or trusted_model is not True:
        raise ValueError("explicit data and trusted model authorization required")
    from adapters.yasa_sleep import predict_sleep
    return asdict(predict_sleep(raw, trusted_model=True,
                                expected_model_sha256=expected_model_sha256, **options))


def plan_neuralbench(**declarations):
    """Preflight only; no evaluation, downloads or scientific promotion."""
    from tools.neurotech_benchmark.guarded_neuralbench import plan_guarded_neuralbench
    return plan_guarded_neuralbench(**declarations)


def hcp_synthetic_demo():
    """Delegate to the family-aware HCP synthetic lane, never participant-only folds.

    This does not execute the pinned real-data protocol or authorize MRI access.
    """
    from tools.hcp_connectomics.demo import synthetic_demo
    return synthetic_demo()


def audit_replay(signal, *, work_dir, chunk_size, interrupt_after_windows, overlap=0):
    """Use a new empty directory: upstream replay replaces its checkpoint files."""
    from tools.streaming.replay import build_replay_audit
    if (type(chunk_size) is not int or chunk_size < 1 or type(overlap) is not int
            or not 0 <= overlap < chunk_size or type(interrupt_after_windows) is not int
            or interrupt_after_windows < 1):
        raise ValueError("valid integer chunk, overlap and positive interruption required")
    if np.ma.isMaskedArray(signal):
        raise ValueError("masked replay signal requires explicit handling")
    data = np.asarray(signal)
    if (data.ndim not in (1, 2) or data.dtype.kind not in "fiu" or not data.size
            or not np.isfinite(data).all()):
        raise ValueError("finite real numeric nonempty replay signal required")
    n = len(data)
    windows = ((n + chunk_size - 1) // chunk_size if overlap == 0 else
               max(0, 1 + (n - chunk_size) // (chunk_size - overlap)))
    if interrupt_after_windows >= windows:
        raise ValueError("interruption must leave at least one window to resume")
    work = Path(work_dir)
    if not work.is_dir() or any(work.iterdir()):
        raise ValueError("existing empty dedicated work directory required")
    result = build_replay_audit(data, chunk_size, work,
                                interrupt_after_windows=interrupt_after_windows,
                                overlap=overlap, track_memory=False).to_dict()
    if not result["interrupted"]["interrupted"] or not result["resumed"]["resumed"]:
        raise RuntimeError("replay did not demonstrate interruption and resume")
    return result


def audit_stream_batch(stream_id, samples, **clock_declarations):
    """Audit supplied LSL-style packets; does not connect to a live stream."""
    from shared.interop.stream_packets import audit_stream_packets
    return asdict(audit_stream_packets(stream_id, samples, **clock_declarations))


def run_eegnet_fold(x_train, y_train, ids_train, x_test, y_test, ids_test, *,
                    sfreq, train_layout, test_layout, authorize_training=False,
                    seed=42, epochs=10):
    """Explicit CPU training only; no pretrained model or dataset acquisition."""
    if authorize_training is not True:
        raise ValueError("explicit local training authorization required")
    from tools.neurotech_benchmark.braindecode import evaluate_eegnet
    return asdict(evaluate_eegnet(x_train, y_train, ids_train, x_test, y_test, ids_test,
                                  sfreq=sfreq, train_layout=train_layout,
                                  test_layout=test_layout, seed=seed, epochs=epochs))


def run_moabb_synthetic(X, y, participant_ids, channel_ids, *, data_is_synthetic=False):
    """NTS's MOABB evaluator is restricted to caller-declared synthetic data."""
    from tools.riemann_moabb_evaluator import evaluate_cross_subject
    return evaluate_cross_subject(X, y, participant_ids, channel_ids,
                                  data_is_synthetic=data_is_synthetic)
