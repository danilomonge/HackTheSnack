"""The nutrition table of a package as extra information for the recipe estimate.

A product's fat per 100 g is the sum of every ingredient's fat times its share, so
each printed value narrows the possible recipes. The match is never exact (printed
values are rounded, generic ingredient data differ from the maker's), therefore a
value counts as a normal distribution around the printed one.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

#: Accepted deviation (one standard deviation): 10 % of the printed value, at least this much.
RELATIVE_SPREAD = 0.10
SMALLEST_SPREAD = {"kcal": 10.0, "fat": 1.0, "carbs": 1.0, "protein": 1.0, "sodium": 40.0}
#: A result further away than this many deviations does not fit the printed value.
MISFIT = 3.0
#: Salt = sodium x 2.5 (Regulation (EU) No 1169/2011, Annex I).
SODIUM_MG_PER_G_SALT = 400.0


@dataclass
class Targets:
    """Printed values that can be used, one row per nutrient."""

    keys: list[str]
    #: content per 100 g: rows = nutrients, columns = ingredients in label order.
    contents: np.ndarray
    values: np.ndarray
    spreads: np.ndarray

    def misfits(self, shares: np.ndarray) -> list[str]:
        """The nutrients a recipe (shares as fractions) misses clearly."""
        distance = np.abs(self.contents @ shares - self.values) / self.spreads
        return [key for key, far in zip(self.keys, distance > MISFIT) if far]


def build(printed: dict[str, float], facts: list[dict | None]) -> Targets | None:
    """
    Args:
        printed: value per 100 g of the product (``kcal``, ``fat``, ``carbs``, ``protein`` in g, ``sodium`` in mg).
        facts: nutrition facts per 100 g of every ingredient in label order, None if unknown.

    Returns:
        The usable values, or None. An ingredient without data counts like the average
        of the product, so it pulls the estimate in no direction. A nutrient known for
        fewer than two ingredients says nothing about their shares and is left out.
    """
    keys, rows = [], []
    for key, value in printed.items():
        contents = [(fact or {}).get(key) for fact in facts]
        if sum(content is not None for content in contents) < 2:
            continue
        keys.append(key)
        rows.append([value if content is None else float(content) for content in contents])
    if not keys:
        return None
    values = np.array([printed[key] for key in keys], dtype=float)
    smallest = np.array([SMALLEST_SPREAD[key] for key in keys])
    return Targets(keys, np.array(rows), values, np.maximum(values * RELATIVE_SPREAD, smallest))
