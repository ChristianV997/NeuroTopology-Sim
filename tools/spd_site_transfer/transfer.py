"""Evaluate fixed SPD features across declared sites without pooling site folds."""

import numpy as np

from tools.spd_epoch_bridge import epoch_covariances
from tools.spd_epoch_bridge.bridge import _names
from tools.spd_matched_benchmark.benchmark import KINDS, _vector, compare_fold
from tools.spd_matched_benchmark.features import _reject_masks, fit_feature_map


def compare_site_holdout(covariances, labels, participants, sites, *, edges):
    """Leave one site out, excluding cross-site participant leakage.

    Participant IDs must be globally aligned. Cross-site participants block
    evaluation rather than silently changing the population. All site folds
    must succeed for aggregates. No independent-fold inference is provided.
    """
    _reject_masks(covariances)
    validator = fit_feature_map(covariances, "log_euclidean")
    validator.transform(covariances)
    cov = np.asarray(covariances)
    y = _vector(labels, len(cov), "labels")
    people = _vector(participants, len(cov), "participants")
    site_ids = _vector(sites, len(cov), "sites")
    names = sorted(set(site_ids))
    if len(names) < 2:
        raise ValueError("at least two declared sites required")
    locations = {}
    for person, site in zip(people, site_ids):
        locations.setdefault(person, set()).add(site)
    if any(len(v) != 1 for v in locations.values()):
        raise ValueError("participant spans sites; declare global grouping before evaluation")
    edges = tuple(edges)
    required_classes = set(y)
    folds = {}
    for site in names:
        test = np.array(site_ids) == site
        train = ~test
        try:
            # A common class support is required for comparable site summaries.
            if set(np.array(y)[test].tolist()) != required_classes:
                raise ValueError("held-out site lacks required class coverage")
            result = compare_fold(cov[train], np.array(y)[train].tolist(), np.array(people)[train].tolist(),
                                  cov[test], np.array(y)[test].tolist(), np.array(people)[test].tolist(),
                                  edges=edges)
            folds[site] = {"status": "DESCRIPTIVE_ONLY", "models": result["models"],
                           "train_sites": sorted(set(np.array(site_ids)[train].tolist()))}
        except (ValueError, RuntimeError, FloatingPointError, np.linalg.LinAlgError) as exc:
            folds[site] = {"status": "ABSTAIN", "reason": str(exc)}
    complete = all(f["status"] == "DESCRIPTIVE_ONLY" for f in folds.values())
    aggregate = None
    if complete:
        aggregate = {}
        for kind in KINDS:
            acc = [folds[s]["models"][kind]["mean_participant_accuracy"] for s in names]
            brier = [folds[s]["models"][kind]["mean_participant_brier_sum"] for s in names]
            base = [folds[s]["models"]["log_euclidean"]["mean_participant_accuracy"] for s in names]
            aggregate[kind] = {"mean_site_accuracy": float(np.mean(acc)),
                               "mean_site_brier_sum": float(np.mean(brier)),
                               "paired_site_accuracy_delta_vs_log": float(np.mean(np.subtract(acc, base)))}
    return {"schema": "NTS.SPDSiteTransfer.v1", "status": "DESCRIPTIVE_ONLY" if complete else "ABSTAIN",
            "standing": "HOLD / CONDITIONAL", "scientific_pass": False,
            "asankhata_firewall_intact": True, "mode": "DIAGNOSTIC_FLOAT_ONLY",
            "site_identity_verified": False, "aggregation": "equal_site_then_equal_participant",
            "inference": "NOT_AVAILABLE_DEPENDENT_FOLDS", "folds": folds, "aggregate": aggregate}


def compare_epoch_site_holdout(epochs, labels, participants, sites, *, channel_ids,
                               reference, unit, shrinkage, edges):
    """Convert aligned in-memory epochs with fixed shrinkage; never read files."""
    _reject_masks(channel_ids)
    if isinstance(channel_ids, (str, bytes)):
        raise ValueError("channel_ids must be a sequence")
    try:
        channel_ids = tuple(channel_ids)
    except TypeError as exc:
        raise ValueError("channel_ids must be a sequence") from exc
    cov = epoch_covariances(epochs, channel_ids=channel_ids, reference=reference,
                            unit=unit, shrinkage=shrinkage)
    report = compare_site_holdout(cov, labels, participants, sites, edges=edges)
    report["input_declarations"] = {"reference": reference, "unit": unit, "shrinkage": float(shrinkage),
                                    "channel_ids": list(_names(channel_ids, cov.shape[1], "channel_ids")),
                                    "provenance_verified": False}
    return report
