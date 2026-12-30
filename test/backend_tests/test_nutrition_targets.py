"""The printed nutrition table narrows the estimate."""

import numpy as np
import pytest

from backend import nutrition_targets
from backend.algorithm.computation import Computation
from backend.recipe_generator import RecipeGenerator


def facts(*fat):
    return [None if value is None else {"fat": value} for value in fat]


def test_estimate_matches_weighted_uniform_recipes():
    """Against plain importance weighting of independent uniform recipes."""
    targets = nutrition_targets.build({"fat": 35.0}, facts(0.0, 60.0, 50.0, 1.0))
    means, variations = Computation.estimate({}, 4, targets)

    rng = np.random.default_rng(1)
    recipes = np.sort(rng.dirichlet(np.ones(4), 400_000), axis=1)[:, ::-1]
    weights = np.exp(-0.5 * ((recipes @ targets.contents.T - targets.values) / targets.spreads) ** 2)[:, 0]
    exact = np.average(recipes, axis=0, weights=weights)
    spread = np.sqrt(np.average((recipes - exact) ** 2, axis=0, weights=weights))
    assert np.abs(means - exact * 100).max() < 0.8
    assert np.abs(variations - spread * 200).max() < 1.2


@pytest.mark.parametrize("seed", range(12))
def test_a_full_label_brings_the_estimate_closer(seed):
    rng = np.random.default_rng(seed)
    n = int(rng.integers(3, 12))
    truth = np.sort(rng.dirichlet(np.ones(n)))[::-1]
    contents = {key: rng.uniform(0, 90, n) for key in ("fat", "carbs", "protein")}
    table = [{key: contents[key][i] for key in contents} for i in range(n)]
    printed = {key: float(values @ truth) for key, values in contents.items()}
    targets = nutrition_targets.build(printed, table)

    means, _ = Computation.estimate({}, n, targets)

    assert abs(means.sum() - 100) < 0.2
    assert (np.diff(means) <= 0.05).all()
    assert targets.misfits(means / 100) == []


def test_impossible_values_are_reported():
    targets = nutrition_targets.build({"fat": 90.0}, facts(0.0, 50.0))
    means, _ = Computation.estimate({}, 2, targets)
    assert means[1] > 45  # as close as the label order allows
    assert targets.misfits(means / 100) == ["fat"]


def test_unknown_ingredients_pull_in_no_direction():
    targets = nutrition_targets.build({"fat": 30.0, "kcal": 400.0}, facts(60.0, None, 0.0))
    assert targets.keys == ["fat"]  # no ingredient lists its energy
    assert targets.contents.tolist() == [[60.0, 30.0, 0.0]]
    assert nutrition_targets.build({"fat": 30.0}, facts(60.0, None)) is None


def test_printed_shares_stay_fixed():
    targets = nutrition_targets.build({"fat": 32.0}, facts(0.0, 50.0, 100.0, 0.0))
    recipe = RecipeGenerator.generate_recipe({"A": 0.5, "B": None, "C": None, "D": None}, targets)
    assert recipe["A"] == {"mean": 50.0, "variation": 0.0}
    shares = [data["mean"] / 100 for data in recipe.values()]
    assert (targets.contents @ shares)[0] == pytest.approx(32, abs=3)
