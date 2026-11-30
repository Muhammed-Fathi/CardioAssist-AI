"""Independent permutation-definition oracle for five-feature explanations.

This helper has no artifact, model, filesystem, or database access. The caller
provides coalition values, computed from the admitted model and its background
inside the isolated verification process. It uses permutations rather than the
subset-weighted formula used by ai.explainability.exact_coalition_shapley_oracle.
"""

from itertools import permutations
import math
from collections.abc import Sequence


def permutation_shapley(coalition_values: Sequence[float], *, feature_count: int) -> tuple[float, float, tuple[float, ...]]:
    """Enumerate feature orderings; coalition index is a feature bit mask.

    Exactly five features are admitted: the fixed D-047 panel. The caller must
    compute every coalition independently, including both endpoints.
    """
    if type(feature_count) is not int or feature_count != 5 or len(coalition_values) != 32:
        raise ValueError("expected the exact five-feature coalition table")
    values = []
    for value in coalition_values:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError("coalition values must be finite numbers")
        values.append(float(value))
    increments: list[list[float]] = [[] for _ in range(feature_count)]
    for order in permutations(range(feature_count)):
        mask = 0
        for feature in order:
            next_mask = mask | (1 << feature)
            delta = values[next_mask] - values[mask]
            if not math.isfinite(delta):
                raise ValueError("non-finite coalition difference")
            increments[feature].append(delta)
            mask = next_mask
    count = math.factorial(feature_count)
    try:
        contributions = tuple(math.fsum(value / count for value in parts) for parts in increments)
    except OverflowError as exc:
        raise ValueError("coalition sum overflow") from exc
    if not all(math.isfinite(value) for value in contributions):
        raise ValueError("non-finite contribution")
    return values[0], values[-1], contributions
