import numpy as np
import pytest

from tools.neurotech_benchmark.block_null import permute_blocks
from tools.neurotech_benchmark import topology_increment as harness


def test_blocks_preserve_order_and_do_not_cross_person_or_stratum():
    people = np.repeat(['a', 'b'], 12)
    strata = np.tile(np.repeat([0, 1], 6), 2)
    blocks = np.tile(np.repeat([0, 1, 2], 2), 4)
    x = np.arange(24)[:, None]
    shuffled, source = permute_blocks(x, people, strata, blocks, seed=7)
    np.testing.assert_array_equal(shuffled, x[source])
    np.testing.assert_array_equal(people[source], people)
    np.testing.assert_array_equal(strata[source], strata)
    assert np.any(source != np.arange(24))
    assert np.all(source[1::2] == source[::2] + 1)
    np.testing.assert_array_equal(source, permute_blocks(x, people, strata, blocks, seed=7)[1])


def test_unequal_blocks_are_not_silently_row_shuffled():
    with pytest.raises(ValueError, match='equal length'):
        permute_blocks(np.arange(3), ['a'] * 3, [0] * 3, [0, 0, 1], seed=0)


def test_misaligned_or_missing_ids_are_refused():
    with pytest.raises(ValueError, match='aligned'):
        permute_blocks(np.arange(3), ['a'], [0] * 3, [0] * 3, seed=0)
    with pytest.raises(ValueError, match='empty'):
        permute_blocks(np.arange(3), ['', 'a', 'a'], [0] * 3, [0] * 3, seed=0)


@pytest.mark.parametrize('identifier', [' ', ' a', 'a ', '\t'])
def test_noncanonical_identifiers_are_refused(identifier):
    with pytest.raises(ValueError, match='identifier'):
        permute_blocks(np.arange(4), [identifier] * 4, [0] * 4, [0, 0, 1, 1], seed=0)


def test_reappearing_block_is_not_treated_as_contiguous():
    with pytest.raises(ValueError, match='reappears'):
        permute_blocks(np.arange(4), ['a'] * 4, [0] * 4, [0, 1, 0, 1], seed=0)


def test_single_block_stratum_is_not_exchangeable():
    with pytest.raises(ValueError, match='at least two blocks'):
        permute_blocks(np.arange(4), ['a'] * 4, [0, 0, 1, 1], [0, 1, 0, 0], seed=0)


def test_interleaved_people_keep_their_own_block_order():
    people = ['a', 'b'] * 4
    blocks = [0, 0, 0, 0, 1, 1, 1, 1]
    _, source = permute_blocks(np.arange(8), people, [0] * 8, blocks, seed=3)
    np.testing.assert_array_equal(np.asarray(people)[source], people)
    assert np.all(source[2:4] == source[:2] + 2)


def test_evaluate_requires_both_block_descriptors():
    x = np.zeros((12, 2))
    with pytest.raises(ValueError, match='together'):
        harness.evaluate(x, x, x, np.arange(12) % 2, np.repeat(list('abcdef'), 2),
                         blocks=np.arange(12))


def test_independent_blocks_are_permuted_as_units_not_individual_rows():
    # Three independent blocks per person; each contains a distinctive trajectory.
    rng = np.random.default_rng(27)
    people = np.repeat(['a', 'b'], 12)
    blocks = np.tile(np.repeat([0, 1, 2], 4), 2)
    x = rng.normal(size=(24, 3))
    _, source = permute_blocks(x, people, np.zeros(24, dtype=int), blocks, seed=11)
    np.testing.assert_array_equal(np.sort(source), np.arange(24))
    np.testing.assert_array_equal(people[source], people)
    for start in range(0, 24, 4):
        selected = source[start:start + 4]
        assert len(np.unique(blocks[selected])) == 1
        np.testing.assert_array_equal(selected - selected[0], np.arange(4))
    assert np.any(source != np.arange(24))
