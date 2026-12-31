"""Gate caller-provisioned frozen probes for matched participant comparisons."""
from copy import deepcopy
from hashlib import sha256
from weakref import WeakSet

from tools.neurotech_benchmark.model_registry import audit_dataset_overlap
from tools.neurotech_benchmark.reve_features import FrozenREVEProbe
from tools.neurotech_benchmark.mind_features import FrozenMINDProbe
from tools.neurotech_benchmark.universal_brain_features import FrozenUniversalBrainProbe

_TYPES = {"reve": FrozenREVEProbe, "mind": FrozenMINDProbe,
          "universal-brain": FrozenUniversalBrainProbe}


def frozen_rival_factory(family, build, *, dataset_id, authorized=False,
                         independent_overlap_evidence=None):
    """Return a fresh-probe factory for matched.compare_participant_folds.

    build is trusted caller code, responsible for offline local provisioning.
    Evidence is a caller declaration, not independent authentication.
    """
    if family not in _TYPES or not callable(build):
        raise ValueError("registered family and trusted local builder required")
    if authorized is not True:
        raise ValueError("explicit license/use authorization required")
    if (type(dataset_id) is not str or not dataset_id
            or dataset_id != dataset_id.strip()
            or type(independent_overlap_evidence) is not str
            or not independent_overlap_evidence.strip()):
        raise ValueError("dataset and documented independent overlap evidence required")
    audit = audit_dataset_overlap('mind-eeg' if family == 'mind' else family, dataset_id)
    if audit.status != "unknown":
        raise ValueError("reported pretraining overlap")
    # Registry unknown is not clearance. The caller must separately document
    # disjointness, and the probe must itself declare the same reviewed dataset.
    seen = WeakSet()

    def factory():
        probe = build()
        if type(probe) is not _TYPES[family]:
            raise ValueError("unexpected frozen probe type")
        if probe in seen:
            raise ValueError("builder reused a frozen probe")
        seen.add(probe)
        config = probe.manifest_config()
        params = config["parameters"]
        source = params.get("source", {})
        if source.get("origin") != "registered":
            raise ValueError("registered local encoder required")
        if params.get("dataset_id") != dataset_id:
            raise ValueError("probe dataset declaration differs")
        if params.get("effective_pretraining_overlap") != "unknown":
            raise ValueError("probe registry overlap must remain unknown")
        return _EvidenceBoundProbe(probe, dataset_id, independent_overlap_evidence)
    return factory


class _EvidenceBoundProbe:
    """Preserve the caller's evidence declaration in matched-fold manifests."""
    def __init__(self, probe, dataset_id, evidence):
        self._probe = probe
        self._dataset_id = dataset_id
        self._digest = sha256(evidence.encode("utf-8")).hexdigest()

    def manifest_config(self):
        config = deepcopy(self._probe.manifest_config())
        config["parameters"]["overlap_evidence"] = {
            "dataset_id": self._dataset_id, "sha256_utf8": self._digest,
            "status": "CALLER_DECLARED_NOT_AUTHENTICATED"}
        return config

    def fit(self, X, y, participant_ids, *, channel_ids):
        self._probe.fit(X, y, participant_ids, channel_ids=channel_ids)
        return self

    def predict(self, X, participant_ids, *, channel_ids):
        return self._probe.predict(X, participant_ids, channel_ids=channel_ids)
