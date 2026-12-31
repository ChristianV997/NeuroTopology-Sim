"""One declared family-disjoint run-pair evaluation on in-memory covariances."""
import numpy as np

from .ledger import audit_records
from .transfer import fit_run_transfer, score_run_transfer


def evaluate_frozen_pairs(records, first, second, *, parcels, edges, acquisition_contract,
                          alpha=1.0, topology=None, topology_contract=None, source_spec=None):
    """Fit on train rows only; score test rows on exactly the same endpoints.

    Each row describes the source acquisition and additionally declares its
    distinct target acquisition. Neither identity nor file provenance is
    authenticated here. Arrays must already be aligned to record order.
    """
    from tools.spd_matched_benchmark.features import _reject_masks, _covariances

    audit = audit_records(records)
    if audit["status"] != "DECLARED_CONSISTENT":
        return {"status": "ABSTAIN", "audit": audit, "scientific_pass": False}
    if (any(r.get("split") not in {"train", "test"} or r["qc"] != "pass" for r in records)
            or {r["split"] for r in records} != {"train", "test"}):
        raise ValueError("explicit train/test split and passing QC required")
    people = [r["participant"] for r in records]
    targets = [r.get("target_acquisition") for r in records]
    sources = [r["acquisition"] for r in records]
    if (len(set(people)) != len(people) or any(not isinstance(t, str) or not t.strip() for t in targets)
            or len(set(targets)) != len(targets) or set(targets) & set(sources)):
        raise ValueError("unique people and distinct source/target acquisitions required")
    for value in (first, second, topology):
        _reject_masks(value)
    x, y = _covariances(first), _covariances(second)
    if len(x) != len(records) or len(y) != len(records):
        raise ValueError("covariances must follow metadata row order")
    topo = None if topology is None else np.asarray(topology)
    if topo is not None and (topo.ndim != 2 or len(topo) != len(records)):
        raise ValueError("topology must follow metadata row order")
    train = np.array([r["split"] == "train" for r in records])
    test = ~train

    def metadata(mask):
        selected = [r for r, use in zip(records, mask) if use]
        return {"participants": [r["participant"] for r in selected],
                "families": [r["family"] for r in selected]}

    model = fit_run_transfer(x[train], y[train], **metadata(train), parcels=parcels, edges=edges,
                             acquisition_contract=acquisition_contract, alpha=alpha,
                             topology=None if topo is None else topo[train], topology_contract=topology_contract,
                             source_spec=source_spec)
    score = score_run_transfer(model, x[test], y[test], **metadata(test), parcels=parcels,
                               acquisition_contract=acquisition_contract,
                               topology=None if topo is None else topo[test], topology_contract=topology_contract)
    return {"status": "DESCRIPTIVE_ONLY", "audit": audit, "score": score,
            "scientific_pass": False, "identity_verified": False}


def evaluate_protocol_pairs(records, first, second, *, parcels, source_spec, expected_protocol_sha256,
                            atlas_asset_digest, protocol_path=None, payload_bindings=None,
                            full_roster=None, eligibility=None, expected_roster_sha256=None,
                            expected_eligibility_sha256=None):
    """Run the pinned candidate's fixed model choices on declared covariances.

    Does not verify atlas assets, preprocessing or permission. The caller must
    independently verify those before supplying arrays. No raw-data loader exists.
    """
    from .protocol import load_protocol
    from .compatibility import endpoint_fingerprint, parcel_order_digest
    from .roster import reconcile_roster
    import re

    if not expected_protocol_sha256:
        raise ValueError("an independently pinned protocol digest is required")
    if not expected_eligibility_sha256:
        raise ValueError("an independently pinned eligibility digest is required")
    bound = load_protocol(protocol_path, expected_sha256=expected_protocol_sha256)
    spec = bound["protocol"]
    # These semantics are implemented by this evaluator, not configurable
    # aliases. A newly pinned document cannot silently change the estimand.
    supported = {"split": "family_disjoint_unstratified",
                 "primary_endpoint": "equal_participant_mean_squared_error_of_target_run_correlation_edges",
                 "covariance": "NTS_epoch_bridge_fixed_trace_shrinkage"}
    if any(spec.get(key) != value for key, value in supported.items()):
        raise ValueError("unsupported protocol evaluation semantics")
    if (not isinstance(atlas_asset_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", atlas_asset_digest)
            or spec["atlas_asset_digest"] == "REQUIRES_VERIFIED_ASSET" or
            atlas_asset_digest != spec["atlas_asset_digest"]):
        raise ValueError("protocol requires a verified, pinned atlas asset digest")
    endpoint_fingerprint(source_spec)
    matches = {"atlas": "atlas", "dataset": "source", "modality": "modality", "reference": "reference",
               "state": "state", "endpoint": "endpoint", "connectivity": "connectivity",
               "censor_rule": "censor_rule", "duration_rule": "duration_rule",
               "run_pair_rule": "run_pair_rule", "qc_rule": "qc_rule"}
    if (source_spec["release"] != spec["source"] or
            any(source_spec[k] != spec[v] for k, v in matches.items()) or
            source_spec["parcel_order_digest"] != parcel_order_digest(parcels)):
        raise ValueError("endpoint differs from protocol or parcel order")
    if not isinstance(records, (list, tuple)) or any(not isinstance(r, dict) for r in records):
        raise ValueError("declared records required")
    if any(r.get("release") != spec["source"] or r.get("modality") != spec["modality"]
           or r.get("run") != spec["source_run"]
           or r.get("target_run") != spec["target_run"] for r in records):
        raise ValueError("record release or run pair differs from protocol")
    roster_audit = reconcile_roster(full_roster, eligibility, records, seed=spec["seed"],
                                    test_fraction=spec["test_fraction"],
                                    expected_sha256=expected_roster_sha256,
                                    expected_eligibility_sha256=expected_eligibility_sha256)
    # Bind both arrays to separately prepared acquisition declarations. This is
    # a swap check, not proof of identity or authorization.
    from .transfer import covariance_digest
    from tools.spd_matched_benchmark.features import _covariances
    if not isinstance(payload_bindings, dict):
        raise ValueError("independently prepared payload bindings required")
    x, y = (_covariances(first, len(parcels)).copy(),
            _covariances(second, len(parcels)).copy())
    if len(x) != len(records) or len(y) != len(records):
        raise ValueError("covariance rows must match the binding ledger")
    for row, a, b in zip(records, x, y):
        binding = payload_bindings.get(row.get("record_id"))
        if (not isinstance(binding, dict) or binding.get("source_acquisition") != row.get("acquisition")
                or binding.get("target_acquisition") != row.get("target_acquisition")
                or binding.get("target_participant") != row.get("participant")
                or binding.get("target_family") != row.get("family")
                or binding.get("target_run") != spec["target_run"]
                or binding.get("target_release") != spec["source"]
                or binding.get("source_sha256") != covariance_digest(a)
                or binding.get("target_sha256") != covariance_digest(b)):
            raise ValueError("source/target covariance binding mismatch")
    if any(b > len(parcels) for a, b in spec["sheaf_groups_zero_based_half_open"]):
        raise ValueError("protocol sheaf group exceeds parcel count")
    groups = [tuple(range(a, b)) for a, b in spec["sheaf_groups_zero_based_half_open"]]
    edges = tuple((groups[a], groups[b]) for a, b in spec["sheaf_edges"])
    # Score the validated snapshots, rather than re-reading caller-owned arrays
    # after checking their digests.
    result = evaluate_frozen_pairs(records, x, y, parcels=parcels, edges=edges,
                    acquisition_contract=source_spec["run_pair_rule"], alpha=spec["ridge_alpha"],
                    source_spec=source_spec)
    result["protocol_sha256"] = bound["sha256"]
    result["roster_audit"] = roster_audit
    result["preprocessing_verified"] = False
    result["executable_real_data"] = False
    if result["status"] == "DESCRIPTIVE_ONLY":
        from .uncertainty import summarize_score
        result["paired_family_uncertainty"] = summarize_score(result["score"])
    return result
