"""Coordinate existing NTS estimators on caller-supplied, precomputed epochs.

This module never discovers datasets, downloads weights, or promotes evidence.
"""
from collections.abc import Mapping
from dataclasses import asdict
from hashlib import sha256
from hmac import compare_digest
from importlib import import_module
from importlib.util import find_spec
import json
import re


_DEPENDENCIES = {
    "matched": ("numpy", "scipy", "sklearn", "pyriemann"),
    "eeg_io": ("mne", "mne_bids"),
    "physiology": ("neurokit2",),
    "benchmark_datasets": ("moabb",),
    "deep_learning": ("torch", "braindecode"),
    "sleep": ("yasa",),
    "streaming": ("pylsl",),
    "topology": ("ripser", "cripser"),
}


def capability_report():
    """Report import discovery only, not runtime validation of a backend."""
    def available(name):
        try:
            return find_spec(name) is not None
        except (ImportError, ValueError):
            return False

    return {
        "status": "DISCOVERY_ONLY",
        "dependencies": {group: {name: available(name) for name in names}
                         for group, names in _DEPENDENCIES.items()},
        "scientific_pass": False,
        "standing": "HOLD / CONDITIONAL",
        "numerical_mode": "DIAGNOSTIC_FLOAT_ONLY",
    }


def run_matched(X, y, participant_ids, *, channel_ids, reference, units, sfreq,
                held_out, dataset_id=None, nuisance=None, nuisance_names=(),
                rivals=None):
    """Run the existing matched comparison with explicit participant folds.

    Dataset identity is a caller declaration, not a verified acquisition.
    Invalid input and estimator errors propagate; no baseline is substituted.
    """
    if dataset_id is not None and (type(dataset_id) is not str or not dataset_id
                                   or dataset_id != dataset_id.strip()):
        raise ValueError("dataset_id must be a canonical string or None")
    missing = [name for name, present in capability_report()["dependencies"]["matched"].items()
               if not present]
    if "numpy" not in missing and any(
            _masked(v) for v in (X, y, participant_ids, channel_ids, nuisance) if v is not None):
        raise ValueError("masked inputs require explicit handling")
    # Input integrity is independent of optional estimators. Do not let an
    # unavailable backend conceal malformed data or overlapping test folds.
    if "numpy" not in missing:
        _preflight(X, y, participant_ids, channel_ids, held_out, reference, units,
                   sfreq, nuisance, nuisance_names)
    if not missing:
        # Discovery alone does not establish that transitive imports work.
        try:
            import_module("pyriemann.estimation")
            import_module("pyriemann.tangentspace")
            import_module("sklearn.linear_model")
            import_module("scipy")
        except ImportError as exc:
            missing.append(exc.name or "unresolved_transitive_dependency")
    if missing:
        return {"status": "ABSTAIN_MISSING_DEPENDENCIES", "missing": missing,
                "provenance": {"dataset_id": dataset_id, "identity_verified": False},
                "scientific_pass": False, "standing": "HOLD / CONDITIONAL",
                "asankhata_firewall_intact": True,
                "numerical_mode": "DIAGNOSTIC_FLOAT_ONLY", "matched": None}

    from tools.neurotech_benchmark.matched import compare_participant_folds

    openneuro_id = dataset_id if dataset_id and re.fullmatch(r"ds[0-9]{6}", dataset_id) else None
    result = compare_participant_folds(
        X, y, participant_ids, channel_ids=channel_ids, reference=reference,
        units=units, sfreq=sfreq, held_out=held_out, rivals=rivals,
        nuisance=nuisance, nuisance_names=nuisance_names,
        openneuro_dataset_id=openneuro_id)
    return {"status": "DESCRIPTIVE_ONLY", "matched": asdict(result),
            "provenance": {"dataset_id": dataset_id, "identity_verified": False},
            "scientific_pass": False, "standing": "HOLD / CONDITIONAL",
            "asankhata_firewall_intact": True,
            "numerical_mode": "DIAGNOSTIC_FLOAT_ONLY"}


def _masked(value):
    import numpy as np
    return bool(np.ma.isMaskedArray(value) and np.ma.getmaskarray(value).any())


def _preflight(X, y, participant_ids, channel_ids, held_out, reference, units,
               sfreq, nuisance, nuisance_names):
    """Check basic array and split integrity without importing optional models."""
    import numpy as np
    from tools.neurotech_benchmark.matched import _array_no_mask, _strings

    x = _array_no_mask(X, "epochs")
    labels = _array_no_mask(y, "labels")
    ids = _strings(participant_ids, "participant IDs")
    channels = _strings(channel_ids, "channel IDs")
    if x.ndim != 3 or min(x.shape) < 1 or x.dtype.kind not in "fiu" or not np.isfinite(x).all():
        raise ValueError("finite real nonempty 3D epochs required")
    if (labels.shape != (len(x),) or labels.dtype.kind not in "iu"
            or len(np.unique(labels)) < 2 or np.any(labels < 0)
            or np.any(labels > np.iinfo(np.int64).max)):
        raise ValueError("integer labels with at least two classes required")
    if len(ids) != len(x) or len(channels) != x.shape[1] or len(set(channels)) != len(channels):
        raise ValueError("one participant per epoch and unique ordered channels required")
    _strings((reference, units), "reference and units")
    if (not isinstance(sfreq, (int, float, np.integer, np.floating))
            or isinstance(sfreq, (bool, np.bool_))):
        raise ValueError("positive finite sampling rate required")
    try:
        sfreq_float = float(sfreq)
    except (OverflowError, ValueError) as exc:
        raise ValueError("sampling rate must be representable as float64") from exc
    if not np.isfinite(sfreq_float) or sfreq_float <= 0:
        raise ValueError("positive finite float64 sampling rate required")
    if nuisance is None:
        if tuple(nuisance_names):
            raise ValueError("nuisance names supplied without values")
    else:
        cov = _array_no_mask(nuisance, "nuisance")
        names = _strings(nuisance_names, "nuisance names")
        if (cov.dtype.kind not in "fiu" or cov.shape != (len(x), len(names))
                or len(set(names)) != len(names) or not np.isfinite(cov).all()):
            raise ValueError("finite nuisance matrix and unique column names required")
    if not isinstance(held_out, Mapping) or len(held_out) < 2:
        raise ValueError("at least two participant folds required")
    _strings(tuple(held_out), "fold IDs")
    groups = [_strings(group, "held-out IDs") for group in held_out.values()]
    assigned = [pid for group in groups for pid in group]
    if len(set(assigned)) != len(assigned) or set(assigned) != set(ids):
        raise ValueError("folds must partition every participant exactly once")
    ids_array = np.asarray(ids)
    for group in groups:
        train = ~np.isin(ids_array, group)
        if not np.array_equal(np.unique(labels[train]), np.unique(labels)):
            raise ValueError("every training fold must contain all classes")
        if nuisance is not None:
            design = np.column_stack((np.ones(len(x)), cov.astype(np.float64)))
            if not np.isfinite(design).all() or np.linalg.matrix_rank(design[train]) != design.shape[1]:
                raise ValueError("finite full-rank training nuisance design required")


def bundle_binding_sha256(bundle):
    """Bind ordered signal/label values to declared row clocks and metadata.

    This is a local declaration digest, not authentication of acquisition.
    Call only on a validated bundle.
    """
    import numpy as np
    if (bundle.X.dtype.kind not in "fiu" or bundle.y.dtype.kind not in "iu"
            or bundle.X.dtype.itemsize > 8 or bundle.y.dtype.itemsize > 8):
        raise ValueError("portable bundle binding requires numeric dtypes of at most 8 bytes")
    x_dtype, y_dtype = bundle.X.dtype.newbyteorder("<"), bundle.y.dtype.newbyteorder("<")
    header = {"schema": "NTS.BundleBinding.v1", "shape": list(bundle.X.shape),
              "x_dtype": x_dtype.str, "y_dtype": y_dtype.str,
              "participants": list(bundle.participant_ids), "channels": list(bundle.channel_ids),
              "reference": bundle.reference, "units": bundle.units, "sfreq": bundle.sfreq,
              "dataset_id": bundle.dataset_id, "windows": [dict(w) for w in bundle.windows]}
    digest = sha256(json.dumps(header, sort_keys=True, separators=(",", ":"),
                               allow_nan=False).encode())
    digest.update(np.asarray(bundle.X, dtype=x_dtype).tobytes(order="C"))
    digest.update(np.asarray(bundle.y, dtype=y_dtype).tobytes(order="C"))
    return digest.hexdigest()


def run_bundle(bundle, *, held_out, expected_participants, rivals=None,
               expected_bundle_sha256=None):
    """Connect the declared input bundle, matched runner and paired reporter.

    The expected roster is supplied separately; missing scores are not zeros.
    This does not verify the truth of the bundle's source declarations.
    """
    from tools.research_input_bundle import Bundle, build_bundle
    from tools.research_comparison_report import report_matched

    if not isinstance(bundle, Bundle):
        raise TypeError("validated Bundle required")
    if isinstance(expected_participants, (str, bytes)):
        raise ValueError("expected roster must be a sequence of participant IDs")
    roster = tuple(expected_participants)
    if (not roster or any(type(p) is not str or not p or p != p.strip() for p in roster)
            or len(set(roster)) != len(roster) or set(roster) != set(bundle.participant_ids)):
        raise ValueError("expected roster must match bundle participants")
    # A frozen dataclass does not make its arrays or dictionaries immutable.
    # Revalidate immediately before use and reject recording identity collisions.
    import numpy as np
    if (len(bundle.windows) != len(bundle.participant_ids) or
            any(w.get("participant") != p or w.get("valid") is not True
                for p, w in zip(bundle.participant_ids, bundle.windows))):
        raise ValueError("window participant and validity bindings required")
    bundle = build_bundle(bundle.X, bundle.y, bundle.participant_ids,
                          channel_ids=bundle.channel_ids, reference=bundle.reference,
                          units=bundle.units, sfreq=bundle.sfreq, dataset_id=bundle.dataset_id,
                          windows=[dict(w) for w in bundle.windows], valid=np.ones(len(bundle.y), dtype=bool))
    recordings = {}
    for person, window in zip(bundle.participant_ids, bundle.windows):
        binding = (person, window["clock"])
        previous = recordings.setdefault(window["recording"], binding)
        if previous != binding:
            raise ValueError("recording identity or clock conflicts across windows")
    binding_digest = bundle_binding_sha256(bundle)
    if expected_bundle_sha256 is not None and (
            type(expected_bundle_sha256) is not str or len(expected_bundle_sha256) != 64
            or not all(c in "0123456789abcdef" for c in expected_bundle_sha256)
            or not compare_digest(binding_digest, expected_bundle_sha256)):
        raise ValueError("bundle binding digest does not match independently pinned value")
    args, kwargs = bundle.runner_args()
    result = run_matched(*args, **kwargs, held_out=held_out, rivals=rivals)
    # Bind only the declared clock fields, not arbitrary caller metadata.
    windows = [{k: w[k] for k in ("participant", "clock", "recording", "start", "stop")}
               for w in bundle.windows]
    result["provenance"]["window_declarations_sha256"] = sha256(
        json.dumps(windows, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()
    result["provenance"]["bundle_binding_sha256"] = binding_digest
    result["provenance"]["bundle_binding_pinned"] = expected_bundle_sha256 is not None
    result["provenance"]["window_binding_verified"] = False
    if result["matched"] is None:
        return result
    # The matched engine scores every model on the same input rows and split
    # manifest. Model weights differ; do not assert decoder equivalence.
    matched = result["matched"]
    binding = {
        "data_sha256": matched["data_sha256"],
        "manifest_sha256": matched["manifest_sha256"],
    }
    result["provenance"]["comparison_binding_kind"] = "SHARED_DATA_AND_SPLIT_MANIFEST_NOT_FITTED_WEIGHTS"
    result["provenance"]["comparison_binding"] = binding
    result["paired_reports"] = {
        name: report_matched(matched, candidate=name, expected_participants=roster,
                             baseline_binding=binding, candidate_binding=binding)
        for name in result["matched"]["participant_accuracy"] if name != "spectral"
    }
    return result
