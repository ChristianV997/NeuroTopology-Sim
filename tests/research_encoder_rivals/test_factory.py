import pytest
from tools.research_encoder_rivals import frozen_rival_factory


def test_missing_authorization_never_builds():
    def forbidden():
        raise AssertionError("builder must not run")
    with pytest.raises(ValueError, match="authorization"):
        frozen_rival_factory("reve", forbidden, dataset_id="ds000001")


def test_missing_overlap_evidence_abstains():
    with pytest.raises(ValueError, match="overlap evidence"):
        frozen_rival_factory("reve", lambda: None, dataset_id="ds000001", authorized=True)


def test_wrong_probe_rejected():
    factory = frozen_rival_factory("reve", lambda: object(), dataset_id="ds000001",
                                   authorized=True, independent_overlap_evidence="fixture review")
    with pytest.raises(ValueError, match="probe type"):
        factory()


def test_declared_evidence_bound_to_manifest(monkeypatch):
    import hashlib
    from types import SimpleNamespace
    import tools.research_encoder_rivals.factory as module

    class Probe:
        def manifest_config(self):
            return {"model_id": "frozen_reve_mean_pool_v1", "parameters": {
                "source": {"origin": "registered"}, "dataset_id": "ds000001",
                "effective_pretraining_overlap": "unknown"}}

        def fit(self, X, y, participant_ids, *, channel_ids):
            return self

        def predict(self, X, participant_ids, *, channel_ids):
            return X

    monkeypatch.setitem(module._TYPES, "reve", Probe)
    monkeypatch.setattr(module, "audit_dataset_overlap",
                        lambda *args: SimpleNamespace(status="unknown"))
    make = module.frozen_rival_factory("reve", Probe, dataset_id="ds000001",
                                      authorized=True, independent_overlap_evidence="review record A")
    probe = make()
    assert probe.manifest_config()["parameters"]["effective_pretraining_overlap"] == "unknown"
    evidence = probe.manifest_config()["parameters"]["overlap_evidence"]
    assert evidence["sha256_utf8"] == hashlib.sha256(b"review record A").hexdigest()
    assert evidence["status"] == "CALLER_DECLARED_NOT_AUTHENTICATED"
    assert probe.fit([], [], [], channel_ids=[]).predict([1], [], channel_ids=[]) == [1]


def test_known_overlap_cannot_be_overridden(monkeypatch):
    from types import SimpleNamespace
    import tools.research_encoder_rivals.factory as module
    monkeypatch.setattr(module, "audit_dataset_overlap",
                        lambda *args: SimpleNamespace(status="known_overlap"))
    with pytest.raises(ValueError, match="reported pretraining overlap"):
        module.frozen_rival_factory("reve", lambda: None, dataset_id="ds000001",
                                    authorized=True, independent_overlap_evidence="review A")


def test_mind_uses_registered_id(monkeypatch):
    import tools.research_encoder_rivals.factory as module
    from tools.neurotech_benchmark.model_registry import audit_dataset_overlap
    seen = []
    def audit(model_id, dataset_id):
        seen.append(model_id)
        return audit_dataset_overlap(model_id, dataset_id)
    monkeypatch.setattr(module, "audit_dataset_overlap", audit)
    module.frozen_rival_factory("mind", lambda: None, dataset_id="ds000001",
                                authorized=True, independent_overlap_evidence="review")
    assert seen == ["mind-eeg"]


def test_singleton_builder_rejected(monkeypatch):
    import tools.research_encoder_rivals.factory as module
    from types import SimpleNamespace

    class Probe:
        def manifest_config(self):
            return {"model_id": "frozen_reve_mean_pool_v1", "parameters": {
                "source": {"origin": "registered"}, "dataset_id": "ds000001",
                "effective_pretraining_overlap": "unknown"}}

    monkeypatch.setitem(module._TYPES, "reve", Probe)
    monkeypatch.setattr(module, "audit_dataset_overlap",
                        lambda *args: SimpleNamespace(status="unknown"))
    singleton = Probe()
    factory = module.frozen_rival_factory("reve", lambda: singleton, dataset_id="ds000001",
                                         authorized=True, independent_overlap_evidence="review")
    first = factory()
    with pytest.raises(ValueError, match="reused"):
        factory()
    assert first.manifest_config()["parameters"]["dataset_id"] == "ds000001"
