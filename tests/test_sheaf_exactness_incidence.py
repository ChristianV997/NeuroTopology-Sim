"""General-graph regressions for scalar readout exactness (synthetic only)."""
import numpy as np
import pytest

from tools.sheaf_scalar_readout.sheaf import (
    CellularSheaf, Edge, LinearReadout, exactness_preserved, reverse_edge_orientation,
)


def fixture(vertices, edges, values, weights):
    edges = [Edge(str(i), u, v) for i, (u, v) in enumerate(edges)]
    sheaf = CellularSheaf(
        vertices=vertices, edges=edges,
        vertex_dim={v: 1 for v in vertices}, edge_dim={e.name: 1 for e in edges},
        restrictions={(v, e.name): np.ones((1, 1)) for e in edges for v in (e.src, e.dst)},
    )
    readout = LinearReadout({e.name: np.array([w]) for e, w in zip(edges, weights)})
    return sheaf, readout, {v: np.array([x]) for v, x in zip(vertices, values)}


def test_incompatible_readout_can_be_exact_on_tree():
    s, r, z = fixture(list("0123"), [("0", "1"), ("1", "2"), ("2", "3")],
                      [0., 1., 1., 1.], [1., 2., 1.])
    exact, cochain, circulation = exactness_preserved(s, r, z)
    assert exact
    assert list(cochain.values()) == [1., 0., 0.]
    assert np.isnan(circulation)  # a tree is not a cycle
    reversed_s = reverse_edge_orientation(s, "1")
    assert exactness_preserved(reversed_s, r, z)[0]


def test_disconnected_cycles_do_not_cancel_each_others_obstruction():
    s, r, z = fixture(list("012345"),
                      [("0", "1"), ("1", "2"), ("2", "0"),
                       ("3", "4"), ("4", "5"), ("5", "3")],
                      [0., 1., 0., 0., 1., 0.], [1., 0., 0., -1., 0., 0.])
    exact, _, circulation = exactness_preserved(s, r, z)
    assert not exact
    assert np.isnan(circulation)  # no single ordered cycle
    assert not exactness_preserved(reverse_edge_orientation(s, "4"), r, z)[0]


def test_single_directed_triangle_retains_circulation():
    s, r, z = fixture(list("012"), [("0", "1"), ("1", "2"), ("2", "0")],
                      [0., 1., 0.], [1., 0., 0.])
    exact, _, circulation = exactness_preserved(s, r, z)
    assert not exact
    assert circulation == pytest.approx(1.)


def test_edgeless_graph_has_only_the_empty_exact_cochain():
    s = CellularSheaf(vertices=["0"], edges=[], vertex_dim={"0": 1},
                      edge_dim={}, restrictions={})
    exact, cochain, circulation = exactness_preserved(s, LinearReadout({}), {"0": np.zeros(1)})
    assert exact and cochain == {}
    assert np.isnan(circulation)
