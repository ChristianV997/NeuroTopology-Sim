import unittest

from tools.hcp_connectomics.roster import freeze_roster, reconcile_roster


class FrozenRosterTests(unittest.TestCase):
    def setUp(self):
        self.roster = [dict(participant=f"p{i}", family=f"f{i // 2}") for i in range(20)]
        self.kw = dict(seed=20261231, test_fraction=.2)
        self.frozen = freeze_roster(self.roster, **self.kw)
        self.decisions = {r['participant']: dict(status='eligible', reason='synthetic pass')
                          for r in self.roster}

    def test_order_independent_and_qc_does_not_reassign(self):
        self.assertEqual(self.frozen, freeze_roster(self.roster[::-1], **self.kw))
        excluded = self.frozen['rows'][0]['participant']
        self.decisions[excluded] = dict(status='excluded', reason='synthetic QC failure')
        rows = [r for r in self.frozen['rows'] if r['participant'] != excluded]
        result = reconcile_roster(self.roster, self.decisions, rows, **self.kw,
                                  expected_sha256=self.frozen['sha256'])
        self.assertEqual(sum(v['excluded'] for v in result['counts'].values()), 1)
        wrong = [dict(r) for r in rows]
        wrong[0]['split'] = 'test' if wrong[0]['split'] == 'train' else 'train'
        with self.assertRaises(ValueError):
            reconcile_roster(self.roster, self.decisions, wrong, **self.kw,
                             expected_sha256=self.frozen['sha256'])

    def test_rejects_missing_duplicate_and_unpinned_records(self):
        rows = self.frozen['rows']
        for bad in (rows[:-1], rows + [rows[0]]):
            with self.assertRaises(ValueError):
                reconcile_roster(self.roster, self.decisions, bad, **self.kw,
                                 expected_sha256=self.frozen['sha256'])
        with self.assertRaises(ValueError):
            reconcile_roster(self.roster, self.decisions, rows, **self.kw, expected_sha256='0' * 64)
        with self.assertRaises(ValueError):
            freeze_roster(self.roster + [self.roster[0]], **self.kw)
        self.decisions.pop('p0')
        with self.assertRaises(ValueError):
            reconcile_roster(self.roster, self.decisions, rows, **self.kw,
                             expected_sha256=self.frozen['sha256'])


if __name__ == '__main__':
    unittest.main()
