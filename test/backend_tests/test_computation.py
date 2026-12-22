"""The estimator against cases whose exact answer is known."""

import numpy as np
import pytest

from backend.algorithm.computation import MIN_SHARE, TOLERANCE, Computation
from backend.recipe_generator import RecipeGenerator


def exact_means(n: int) -> np.ndarray:
    """Mean shares of a uniform descending recipe of n ingredients, in percent."""
    ordered = np.array([sum(1.0 / k for k in range(i, n + 1)) / n for i in range(1, n + 1)])
    return 100 * (MIN_SHARE + (1 - n * MIN_SHARE) * ordered)


@pytest.mark.parametrize("n", [2, 3, 5, 10, 15, 30])
def test_means_match_the_exact_values_without_any_printed_share(n):
    means, variations = Computation.estimate({}, n)
    assert np.abs(means - exact_means(n)).max() < 0.8
    assert abs(means.sum() - 100) < 0.2
    assert (variations > 0).all()


@pytest.mark.parametrize("seed", range(40))
def test_estimates_respect_every_label(seed):
    rng = np.random.default_rng(seed)
    n = int(rng.integers(2, 16))
    shares = np.sort(rng.dirichlet(np.ones(n)))[::-1]
    shares = MIN_SHARE + (1 - n * MIN_SHARE) * shares
    fixed = {i: float(round(shares[i], 4)) for i in range(n) if rng.random() < 0.4}

    means, variations = Computation.estimate(fixed, n)

    assert abs(means.sum() - 100) < 0.2
    assert (np.diff(means) <= 0.05).all()
    assert (means > 0).all() and (variations >= 0).all()
    for i, value in fixed.items():
        assert means[i] == pytest.approx(value * 100, abs=0.006) and variations[i] == 0


def test_shares_between_equal_printed_values_are_forced_and_the_rest_still_varies():
    means, variations = Computation.estimate({0: 0.3, 2: 0.3}, 5)
    assert means[:3].tolist() == [30, 30, 30] and variations[:3].tolist() == [0, 0, 0]
    assert variations[3] > 1 and variations[4] > 1
    assert means[3] + means[4] == pytest.approx(10, abs=0.02)


@pytest.mark.parametrize(
    "fixed, n",
    [({0: 0.4, 2: 0.05}, 3), ({0: 0.99, 1: 0.5}, 3), ({1: 0.1, 2: 0.2}, 4), ({0: 0.3}, 3), ({1: 0.6}, 3)],
)
def test_impossible_labels_return_none(fixed, n):
    assert Computation.estimate(fixed, n) is None


def test_rounded_thirds_are_accepted():
    assert 1 - 3 * 0.3333 < TOLERANCE
    means, _ = Computation.estimate({0: 0.3333}, 3)
    assert means.tolist() == [33.33, 33.33, 33.33]


def test_the_same_label_gives_the_same_numbers():
    label = {"A": None, "B": None, "C": 0.1, "D": None, "E": None}
    assert RecipeGenerator.generate_recipe(label) == RecipeGenerator.generate_recipe(label)


def test_printed_values_out_of_order_give_no_recipe():
    assert RecipeGenerator.generate_recipe({"A": 0.4, "B": None, "C": 0.1, "D": None, "E": 0.2}) is None
