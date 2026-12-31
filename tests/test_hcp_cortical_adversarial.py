import numpy as np
import pytest

from tools.hcp_connectomics.cortical import cortical_spin_test


def fixture():
    xyz = np.array([[-0.6, 0.8, 0], [-0.6, -0.8, 0],
                    [0.6, 0.8, 0], [0.6, -0.8, 0]])
    return dict(coordinates=xyz, hemisphere=[0, 0, 1, 1], mask=[True] * 4,
                parcel_ids=("a", "b", "c", "d"), draws=1,
                spin_indices=np.array([[1], [0], [3], [2]]))


def test_extreme_common_scale_preserves_correlation():
    x = np.arange(1., 5.)
    y = np.array([2., 4., 1., 3.])
    args = fixture()
    reference = cortical_spin_test(x, y, **args)
    args["coordinates"] *= 1e200
    scaled = cortical_spin_test(x * 1e200, y * 1e200, **args)
    assert scaled["r"] == pytest.approx(reference["r"])
    assert scaled["spin_p_two_sided"] == reference["spin_p_two_sided"]


def test_duplicate_centroids_rejected():
    args = fixture()
    args["coordinates"][1] = args["coordinates"][0]
    with pytest.raises(ValueError, match="distinct"):
        cortical_spin_test([1, 2, 3, 4], [4, 3, 2, 1], **args)


@pytest.mark.parametrize("field", ["x", "y", "coordinates"])
def test_complex_inputs_not_silently_projected(field):
    args = fixture()
    x, y = np.arange(4.), np.arange(4.)[::-1]
    if field == "coordinates":
        args[field] = args[field].astype(complex) + 1j
    elif field == "x":
        x = x + 1j
    else:
        y = y + 1j
    with pytest.raises(ValueError, match="real numeric"):
        cortical_spin_test(x, y, **args)


def test_nonhemispheric_or_duplicate_spins_rejected():
    args = fixture()
    args["spin_indices"] = np.array([[2], [1], [0], [3]])
    with pytest.raises(ValueError, match="crosses hemispheres"):
        cortical_spin_test([1, 2, 3, 4], [4, 3, 2, 1], **args)
    args["draws"] = 2
    args["spin_indices"] = np.array([[1, 1], [0, 0], [3, 3], [2, 2]])
    with pytest.raises(ValueError, match="duplicate or identity"):
        cortical_spin_test([1, 2, 3, 4], [4, 3, 2, 1], **args)


def test_supplied_nonspatial_permutation_remains_unverified():
    result = cortical_spin_test([1, 2, 3, 4], [4, 3, 2, 1], **fixture())
    assert result["index_origin"] == "caller_supplied_unverified"
    assert result["surface_provenance_verified"] is False
    assert result["scientific_pass"] is False
