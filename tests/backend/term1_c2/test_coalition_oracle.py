"""Synthetic-only independent oracle probes; no model files or training rows."""

import math
import unittest

from backend.app.term1_c2.coalition_oracle import permutation_shapley


class PermutationOracleTests(unittest.TestCase):
    def test_additive_game(self):
        weights = (0.5, -1.25, 3.0, 2.5, -0.75)
        values = [2.0 + sum(w for i, w in enumerate(weights) if mask & (1 << i)) for mask in range(32)]
        base, target, contributions = permutation_shapley(values, feature_count=5)
        self.assertEqual(base, 2.0)
        self.assertEqual(target, 6.0)
        self.assertEqual(contributions, weights)
        self.assertAlmostEqual(base + math.fsum(contributions), target)

    def test_interaction_game(self):
        # A two-feature interaction is divided evenly; other features are dummies.
        values = [8.0 if mask & 3 == 3 else 0.0 for mask in range(32)]
        base, target, contributions = permutation_shapley(values, feature_count=5)
        self.assertEqual((base, target, contributions), (0.0, 8.0, (4.0, 4.0, 0.0, 0.0, 0.0)))

    def test_overflow_is_rejected(self):
        values = [-1e308] * 32
        values[1] = 1e308
        with self.assertRaises(ValueError):
            permutation_shapley(values, feature_count=5)

    def test_refuses_wrong_shape_and_nonfinite(self):
        for values, count in (([0.0] * 16, 5), ([0.0] * 32, 4), ([0.0] * 32, 5.0), ([0.0] * 32, True), ([0.0] * 31 + [float('nan')], 5), ([0.0] * 31 + [float('inf')], 5), ([0.0] * 31 + [True], 5), ([0.0] * 31 + [10**1000], 5), (None, 5)):
            with self.subTest(values=values, count=count), self.assertRaises(ValueError):
                permutation_shapley(values, feature_count=count)


if __name__ == '__main__':
    unittest.main()
