"""Synthetic regression tests for protocol-bound diagnostics; no MRI access."""
import unittest

import numpy as np

from tools.hcp_connectomics.transfer import fit_run_transfer, score_run_transfer


class TransferAdversarialTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(123)
        a = rng.normal(size=(12, 4, 4))
        self.x = a @ a.swapaxes(1, 2) + np.eye(4)
        b = rng.normal(size=(12, 4, 4))
        self.y = b @ b.swapaxes(1, 2) + np.eye(4)
        self.kw = dict(participants=[f'p{i}' for i in range(12)],
                       families=[f'f{i}' for i in range(12)],
                       parcels=('a', 'b', 'c', 'd'),
                       edges=(((0, 1, 2), (1, 2, 3)),), acquisition_contract='toy')

    def test_linear_combinations_do_not_count_as_increment(self):
        sd = np.sqrt(np.diagonal(self.x, axis1=1, axis2=2))
        corr = self.x / sd[:, :, None] / sd[:, None, :]
        topo = (corr[:, 0, 1] + corr[:, 1, 2])[:, None]
        model = fit_run_transfer(self.x, self.y, **self.kw, topology=topo,
                                 topology_contract='synthetic')
        self.assertEqual(model.topology_keep, ())
        result = score_run_transfer(model, self.x[:1], self.y[:1], participants=['q'],
                    families=['g'], parcels=self.kw['parcels'], acquisition_contract='toy',
                    topology=topo[:1], topology_contract='synthetic')
        self.assertEqual(result['topology_augmentation'], 'ABSTAIN_NO_NOVEL_COLUMNS')
        self.assertNotIn('ordinary_plus_topology_ridge', result['mean_mse'])

    def test_fitted_arrays_cannot_be_mutated(self):
        model = fit_run_transfer(self.x, self.y, **self.kw)
        with self.assertRaises(ValueError):
            model.maps[0]._reference.setflags(write=True)
        for ridge in model.models:
            for value in (ridge.mean, ridge.scale, ridge.target_mean, ridge.train_z, ridge.dual):
                with self.assertRaises(ValueError):
                    value.setflags(write=True)
                with self.assertRaises(ValueError):
                    value.flat[0] = 0

    def test_test_values_do_not_affect_fitted_model(self):
        model = fit_run_transfer(self.x, self.y, **self.kw)
        before = model.models[0].dual.copy()
        score_run_transfer(model, self.x[:1], self.y[:1] * 2, participants=['q'],
                           families=['g'], parcels=self.kw['parcels'], acquisition_contract='toy')
        np.testing.assert_array_equal(model.models[0].dual, before)


if __name__ == '__main__':
    unittest.main()
