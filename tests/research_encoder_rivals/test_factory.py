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
