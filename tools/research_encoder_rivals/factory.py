"""Gate caller-provisioned frozen probes for matched participant comparisons."""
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
    audit = audit_dataset_overlap(family, dataset_id)
    if audit.status != "unknown":
        raise ValueError("reported pretraining overlap")
    # Registry unknown is not clearance. The caller must separately document
    # disjointness, and the probe must itself declare the same reviewed dataset.
    def factory():
        probe = build()
        if type(probe) is not _TYPES[family]:
            raise ValueError("unexpected frozen probe type")
        config = probe.manifest_config()
        params = config["parameters"]
        source = params.get("source", {})
        if source.get("origin") != "registered":
            raise ValueError("registered local encoder required")
        if params.get("dataset_id") != dataset_id:
            raise ValueError("probe dataset declaration differs")
        if params.get("effective_pretraining_overlap") != "documented_disjoint":
            raise ValueError("probe overlap not documented disjoint")
        return probe
    return factory
