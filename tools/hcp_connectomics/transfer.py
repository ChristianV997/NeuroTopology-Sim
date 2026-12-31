"""Frozen run-to-run diagnostics using NTS's existing SPD feature maps.

No data loading. Inputs must already be aligned to the same parcel definition,
reference and acquisition convention. Scores are descriptive, not p-values.
"""
from dataclasses import dataclass, replace
import hashlib

import numpy as np

from tools.spd_matched_benchmark.features import _covariances, _reject_masks, fit_feature_map


def _names(values, label):
    _reject_masks(values)
    if isinstance(values, (str, bytes)):
        raise ValueError(f"{label} must be a sequence")
    values = tuple(values)
    if not values or any(not isinstance(v, str) or not v.strip() or v != v.strip()
                         for v in values) or len(set(values)) != len(values):
        raise ValueError(f"{label} must be nonempty unique identifiers")
    return values


def _corr_edges(cov):
    sd = np.sqrt(np.diagonal(cov, axis1=1, axis2=2))
    corr = cov / sd[:, :, None] / sd[:, None, :]
    i, j = np.triu_indices(cov.shape[1], 1)
    return corr[:, i, j]


def covariance_digest(cov):
    """Bind a canonical float64 covariance payload, not its scientific identity."""
    _reject_masks(cov)
    x = _covariances(np.asarray(cov)[None])[0].astype("<f8", copy=False)
    return hashlib.sha256(x.tobytes(order="C")).hexdigest()


def _pairs(x, y, people, families, parcels):
    _reject_masks(families)
    if isinstance(families, (str, bytes)):
        raise ValueError("families must be a sequence")
    people, families, parcels = (_names(people, "participants"), tuple(families),
                                 _names(parcels, "parcels"))
    x = _covariances(x, len(parcels))
    y = _covariances(y, len(parcels))
    if len(x) != len(y) or len(x) != len(people) or len(families) != len(people):
        raise ValueError("one aligned run pair and family per participant required")
    if len(parcels) < 3 or any(not isinstance(f, str) or not f.strip() or f != f.strip()
                               or f.lower() in {"unknown", "none", "n/a"} for f in families):
        raise ValueError("at least three parcels and known family IDs required")
    return x, y, people, families, parcels


@dataclass(frozen=True)
class _Ridge:
    mean: np.ndarray
    scale: np.ndarray
    target_mean: np.ndarray
    train_z: np.ndarray
    dual: np.ndarray

    def predict(self, features):
        z = (features - self.mean) / self.scale
        return (z @ self.train_z.T) @ self.dual + self.target_mean


def _immutable_array(value):
    # Frozen dataclasses do not freeze their NumPy members.
    array = np.ascontiguousarray(value, dtype=np.float64)
    return np.frombuffer(array.tobytes(), dtype=array.dtype).reshape(array.shape)


def _fit_ridge(x, y, alpha):
    mean, scale, ym = x.mean(axis=0), x.std(axis=0), y.mean(axis=0)
    scale = np.where(scale > 1e-12, scale, 1.0)
    z = (x - mean) / scale
    # Dual form bounds the solve by the number of training participants.
    dual = np.linalg.solve(z @ z.T + alpha * np.eye(len(z)), y - ym)
    return _Ridge(*(_immutable_array(v) for v in (mean, scale, ym, z, dual)))


@dataclass(frozen=True)
class FrozenRunTransfer:
    parcels: tuple
    train_people: frozenset
    train_families: frozenset
    maps: tuple
    models: tuple
    acquisition_contract: str
    alpha: float
    topology_contract: str | None
    topology_columns: int
    topology_keep: tuple
    source_endpoint_sha256: str | None


def _topology_block(value, n, contract):
    _reject_masks(value)
    if not isinstance(contract, str) or not contract.strip():
        raise ValueError("explicit topology feature contract required")
    x = np.asarray(value)
    if x.dtype.kind not in "fiu" or x.ndim != 2 or len(x) != n or x.shape[1] < 1 or not np.isfinite(x).all():
        raise ValueError("finite aligned topology feature rows required")
    return x.astype(float, copy=False)


def fit_run_transfer(first, second, *, participants, families, parcels, edges,
                     acquisition_contract, alpha=1.0, topology=None, topology_contract=None, source_spec=None):
    """Fit only on training pairs. Contract names the fixed atlas/run/QC convention."""
    x, y, people, fam, parcels = _pairs(first, second, participants, families, parcels)
    if not isinstance(acquisition_contract, str) or not acquisition_contract.strip():
        raise ValueError("explicit acquisition contract required")
    if isinstance(alpha, bool) or not np.isfinite(alpha) or alpha <= 0:
        raise ValueError("positive finite ridge penalty required")
    if len(set(fam)) < 2:
        raise ValueError("at least two training families required")
    endpoint_sha = None
    if source_spec is not None:
        from .compatibility import endpoint_fingerprint, parcel_order_digest
        endpoint_sha = endpoint_fingerprint(source_spec)
        if (source_spec["run_pair_rule"] != acquisition_contract or
                source_spec["parcel_order_digest"] != parcel_order_digest(parcels)):
            raise ValueError("source endpoint differs from training contract or parcel order")
    maps = tuple(fit_feature_map(x, kind, edges=edges if kind == "sheaf" else (),
                                 normalize_log_scale=True)
                 for kind in ("airm", "sheaf"))
    maps = tuple(replace(m, _reference=_immutable_array(m.reference))
                 if m.reference is not None else m for m in maps)
    ordinary = _corr_edges(x)
    features = (ordinary, maps[0].transform(x), maps[1].transform(x))
    n_topology, keep = 0, ()
    if topology is not None:
        topo = _topology_block(topology, len(x), topology_contract)
        n_topology = topo.shape[1]
        # Training-only span guard. A saturated training span cannot establish
        # an incremental direction; abstain on augmentation in that case.
        base = np.column_stack((np.ones(len(ordinary)), ordinary))
        u, singular, _ = np.linalg.svd(base, full_matrices=False)
        tol = max(base.shape) * np.finfo(float).eps * singular[0]
        basis = u[:, singular > tol]
        retained = []
        for j in range(topo.shape[1]):
            col = topo[:, j]
            residual = col - basis @ (basis.T @ col)
            if np.linalg.norm(residual) <= 1e-10 * max(np.linalg.norm(col), np.finfo(float).tiny):
                continue
            retained.append(j)
            # Extend the training span so subsequent dependent columns cannot
            # change ridge regularization by duplicating a retained direction.
            basis = np.column_stack((basis, residual / np.linalg.norm(residual)))
        keep = tuple(retained)
        features += (topo,)
        if keep:
            features += (np.column_stack((ordinary, topo[:, keep])),)
    elif topology_contract is not None:
        raise ValueError("topology contract without features")
    target = _corr_edges(y)
    models = tuple(_fit_ridge(f, target, float(alpha)) for f in features)
    return FrozenRunTransfer(parcels, frozenset(people), frozenset(fam), maps, models,
                             acquisition_contract, float(alpha), topology_contract, n_topology, keep, endpoint_sha)


def score_run_transfer(model, first, second, *, participants, families, parcels,
                       acquisition_contract, topology=None, topology_contract=None):
    """Score a frozen model on disjoint families; never refit on evaluation data."""
    x, y, people, fam, parcels = _pairs(first, second, participants, families, parcels)
    if parcels != model.parcels or acquisition_contract != model.acquisition_contract:
        raise ValueError("parcel order or acquisition contract differs from training")
    if set(people) & model.train_people or set(fam) & model.train_families:
        raise ValueError("participant/family overlap with training")
    target = _corr_edges(y)
    features = (_corr_edges(x), *(m.transform(x) for m in model.maps))
    names = ("persistence", "ordinary_ridge", "airm_ridge", "sheaf_ridge")
    if model.topology_columns:
        if topology is None or topology_contract != model.topology_contract:
            raise ValueError("frozen topology feature contract required")
        topo = _topology_block(topology, len(x), topology_contract)
        if topo.shape[1] != model.topology_columns:
            raise ValueError("topology feature dimension differs from training")
        features += (topo,)
        names += ("topology_ridge",)
        if model.topology_keep:
            features += (np.column_stack((features[0], topo[:, model.topology_keep])),)
            names += ("ordinary_plus_topology_ridge",)
    elif topology is not None or topology_contract is not None:
        raise ValueError("model was not fitted with topology")
    predictions = (features[0], *(m.predict(f) for m, f in zip(model.models, features)))
    losses = {name: np.mean((pred - target) ** 2, axis=1) for name, pred in zip(names, predictions)}
    # Give each participant equal weight; retain family labels for later block inference.
    return {"status": "DESCRIPTIVE_ONLY", "scientific_pass": False,
            "standing": "HOLD / CONDITIONAL", "asankhata_firewall_intact": True,
            "mode": "DIAGNOSTIC_FLOAT_ONLY", "inference": "NOT_COMPUTED",
            "topology_augmentation": ("NOT_REQUESTED" if not model.topology_columns else
                                      "DESCRIPTIVE_ONLY" if model.topology_keep else "ABSTAIN_NO_NOVEL_COLUMNS"),
            "n_participants": len(people), "n_families": len(set(fam)),
            "mean_mse": {k: float(v.mean()) for k, v in losses.items()},
            "participants": [{"participant": p, "family": f,
                              "mse": {k: float(v[i]) for k, v in losses.items()}}
                             for i, (p, f) in enumerate(zip(people, fam))]}


def paired_release_sensitivity(model, records, first_by_record, target_by_acquisition, *,
                               left, right, left_pipeline, right_pipeline, parcels,
                               acquisition_contract, target_bindings, topology_by_record=None,
                               expected_acquisitions=None):
    """Compare frozen predictions against one fixed target on exact paired QC support.

    The caller supplies canonical acquisition crosswalks and a single reference
    target per acquisition. Missing arrays are errors, not silently dropped.
    """
    from .ledger import pair_releases

    ledger = pair_releases(records, left=left, right=right, left_pipeline=left_pipeline,
                           right_pipeline=right_pipeline, expected_acquisitions=expected_acquisitions)
    if ledger["status"] != "DECLARED_PAIRS":
        return {"status": "ABSTAIN", "ledger": ledger, "scientific_pass": False}
    rows = {r["record_id"]: r for r in records}
    pairs = [p for p in ledger["pairs"] if p["status"] == "PAIRED"]
    people = [rows[p["left_record"]]["participant"] for p in pairs]
    families = [rows[p["left_record"]]["family"] for p in pairs]
    if len(set(people)) != len(people):
        raise ValueError("select one acquisition per participant before paired scoring")
    try:
        target_ids = set()
        for p in pairs:
            binding = target_bindings[p["acquisition"]]
            if (binding["source_acquisition"] != p["acquisition"] or
                    not isinstance(binding["target_acquisition"], str) or
                    not binding["target_acquisition"].strip() or
                    binding["target_acquisition"] == p["acquisition"] or
                    binding["target_acquisition"] in target_ids or
                    binding["covariance_sha256"] != covariance_digest(target_by_acquisition[p["acquisition"]])):
                raise ValueError("target binding or covariance digest mismatch")
            target_ids.add(binding["target_acquisition"])
        target = np.stack([target_by_acquisition[p["acquisition"]] for p in pairs])
        sides = [np.stack([first_by_record[p[key]] for p in pairs])
                 for key in ("left_record", "right_record")]
        topologies = ([np.stack([topology_by_record[p[key]] for p in pairs])
                       for key in ("left_record", "right_record")]
                      if topology_by_record is not None else [None, None])
    except KeyError as exc:
        raise ValueError("missing covariance or target binding for a declared paired acquisition") from exc
    scores = [score_run_transfer(model, side, target, participants=people, families=families,
                                 parcels=parcels, acquisition_contract=acquisition_contract,
                                 topology=topo, topology_contract=model.topology_contract)
              for side, topo in zip(sides, topologies)]
    delta = {k: scores[1]["mean_mse"][k] - v for k, v in scores[0]["mean_mse"].items()}
    return {"status": "DESCRIPTIVE_ONLY", "scientific_pass": False, "ledger": ledger,
            "left": scores[0], "right": scores[1], "right_minus_left_mse": delta,
            "target_policy": "fixed_reference_target"}


def epoch_features(epochs, *, channel_ids, reference, unit, shrinkage, include_topology=False):
    """Reuse NTS's fixed-shrinkage epoch bridge and optional persistence extractor.

    Persistence requires the existing optional ripser dependency; it is never
    replaced by zeros or a graph surrogate when unavailable.
    """
    from tools.spd_epoch_bridge import epoch_covariances

    cov = epoch_covariances(epochs, channel_ids=channel_ids, reference=reference,
                            unit=unit, shrinkage=shrinkage)
    topo = None
    if include_topology:
        from tools.neurotech_benchmark.topology_increment import topology_features
        topo = topology_features(epochs)
    return cov, topo
