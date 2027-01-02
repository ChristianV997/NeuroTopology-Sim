import importlib.util
from pathlib import Path
import unittest

PATH = Path(__file__).resolve().parents[1] / "research/consolidation_2026-12/matrix_bilinear_certificate.py"
spec = importlib.util.spec_from_file_location("matrix_bilinear_certificate", PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class BilinearCertificateTests(unittest.TestCase):
    def test_naive_two_by_two_and_corruption(self):
        terms = []
        for i in range(2):
            for j in range(2):
                for k in range(2):
                    terms.append(tuple(tuple(int(t == p) for t in range(4))
                                       for p in (2*i+j, 2*j+k, 2*i+k)))
        self.assertEqual(module.verify(2, terms)["rank_upper"], 8)
        self.assertFalse(module.verify(2, terms[:-1])["valid"])

    def test_reject_float_and_shape(self):
        for terms in [[], [([1.0], [1], [1])], [([1, 2], [1], [1])]]:
            with self.assertRaises(ValueError):
                module.verify(1, terms)
