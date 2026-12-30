"""Uniform sampling of every recipe that is consistent with a food label.

A label lists ingredients from most to least used and prints some shares, so the
unknown ones lie in a polytope: descending order, fixed values, sum 100 %. This
module samples it uniformly and reports mean and spread of every share.

The polytope has a simple structure that is used directly (NumPy only, so the
browser and the desktop behave identically):

* every unknown share lies between the next printed value below it and the
  printed value above it, and unknown neighbours are in descending order;
* all unknown shares together must add up to what the printed ones leave.

That gives a starting point well inside the polytope without solving a linear
program, and makes shares that the label forces to one value easy to detect.

Sampling is hit-and-run (a slice sampler): from the current point, take a random
direction that keeps the sum, and jump to a uniform point of the segment that
stays inside. Many chains run side by side (vectorised), and during the burn-in
the directions adapt to the shape of the polytope, which makes long, thin ones
mix quickly.

With the printed nutrition table (``nutrition_targets``) recipes are no longer all
equally likely: the density is a normal distribution around the printed values. Along
a line that is a parabola, so the slice is an interval that can be written down.
"""

from __future__ import annotations

import hashlib

import numpy as np

from ..nutrition_targets import Targets

#: Every ingredient on the label is present: smallest share assumed (0.01 %).
MIN_SHARE = 1e-4
#: Printed values are rounded (33.33 % three times is 100 %): accepted mismatch.
TOLERANCE = 5e-4

CHAINS = 256
ADAPTATION_ROUNDS = 4
SNAPSHOTS = 40


class Computation:
    """Estimates the unknown shares of a recipe."""

    @staticmethod
    def estimate(
        fixed: dict[int, float], number_of_ingredients: int, targets: Targets | None = None
    ) -> tuple[np.ndarray, np.ndarray] | None:
        """
        Args:
            fixed: ingredient index (label order) -> known share as a fraction.
            number_of_ingredients: length of the ingredient list.
            targets: printed nutrition values the recipe should have, if any.

        Returns:
            (means, variations) in percent, where the variation is twice the
            standard deviation; None if no recipe satisfies the label. The same
            label always gives the same numbers.
        """
        n = number_of_ingredients
        values = np.zeros(n)
        low = np.zeros(n)
        high = np.ones(n)

        ceiling = 1.0
        for i in range(n):
            if i in fixed:
                if not 0.0 <= fixed[i] <= ceiling + 1e-9:
                    return None  # above a printed value higher up in the list
                ceiling = values[i] = fixed[i]
            high[i] = ceiling
        floor = min(MIN_SHARE, 1.0 / max(n, 1))
        for i in range(n - 1, -1, -1):
            if i in fixed:
                floor = fixed[i]
            low[i] = min(floor, high[i])

        unknown = [i for i in range(n) if i not in fixed]
        # Between two equal printed values there is nothing to estimate.
        free = [i for i in unknown if high[i] - low[i] > 1e-9]
        for i in unknown:
            values[i] = low[i]

        remaining = 1.0 - (values.sum() - low[free].sum())
        lowest, highest = low[free].sum(), high[free].sum()
        if not lowest - TOLERANCE <= remaining <= highest + TOLERANCE:
            return None

        spread = np.zeros(n)
        if free:
            if remaining <= lowest + 1e-9:
                values[free] = low[free]
            elif remaining >= highest - 1e-9:
                values[free] = high[free]
            else:
                pull = None
                if targets is not None:
                    values[free] = 0.0
                    pull = (
                        (targets.contents[:, free] / targets.spreads[:, None]).T,
                        (targets.values - targets.contents @ values) / targets.spreads,
                    )
                samples = Computation._sample(free, low, high, remaining, Computation._seed(fixed, n), pull)
                values[free] = samples.mean(axis=0)
                spread[free] = samples.std(axis=0)

        return np.round(values * 100, 2), np.round(spread * 200, 2)

    @staticmethod
    def _seed(fixed: dict[int, float], n: int) -> int:
        label = repr((n, sorted((i, round(v, 6)) for i, v in fixed.items())))
        return int.from_bytes(hashlib.sha256(label.encode()).digest()[:8], "big")

    @staticmethod
    def _start(free: list[int], low: np.ndarray, high: np.ndarray, remaining: float) -> np.ndarray:
        """A point strictly inside: every share the same fraction of its range, slightly staggered."""
        lo, hi = low[free], high[free]
        fraction = (remaining - lo.sum()) / (hi.sum() - lo.sum())
        positions = np.full(len(free), fraction)
        start = 0
        while start < len(free):
            end = start + 1
            while end < len(free) and free[end] == free[end - 1] + 1:
                end += 1
            size = end - start
            if size > 1:  # unknown neighbours must not start out equal
                positions[start:end] += np.linspace(0.5, -0.5, size) * min(fraction, 1.0 - fraction)
            start = end
        return lo + positions * (hi - lo)

    @staticmethod
    def _label_directions(free, low, high, remaining, rng):
        """
        Random directions already shaped like the polytope, to start from.

        A run of unknown neighbours is described by the steps between them
        (share = sum of the steps below). Between two printed values the steps
        are alike; without a printed value above, the j-th step is j times
        smaller, which is the exact shape of a label without any percentages.
        """
        blocks: list[tuple[int, int]] = []
        start = 0
        while start < len(free):
            end = start + 1
            while end < len(free) and free[end] == free[end - 1] + 1:
                end += 1
            blocks.append((start, end))
            start = end
        slack = max(remaining - float(low[free].sum()), 1e-9)

        def draw() -> np.ndarray:
            direction = np.empty((CHAINS, len(free)))
            for start, end in blocks:
                size, first = end - start, free[start]
                if first == 0:  # nothing printed above
                    steps = rng.standard_normal((CHAINS, size))
                    steps -= steps.mean(axis=1, keepdims=True)
                    steps *= slack / size / np.arange(1, size + 1)
                else:
                    steps = rng.standard_normal((CHAINS, size + 1))
                    steps -= steps.mean(axis=1, keepdims=True)
                    steps = steps[:, 1:] * ((high[first] - low[first]) / (size + 1))
                direction[:, start:end] = np.cumsum(steps[:, ::-1], axis=1)[:, ::-1]
            return direction

        return draw

    @staticmethod
    def _sample(free: list[int], low: np.ndarray, high: np.ndarray, remaining: float, seed: int, pull=None) -> np.ndarray:
        """
        Samples (rows) of the unknown shares: uniform, or with ``pull = (contents, goal)``
        weighted by ``exp(-|sample @ contents - goal|^2 / 2)``.
        """
        k = len(free)
        if k == 1:
            return np.array([[remaining]])

        # Every constraint reads "v[small] <= v[large]", where v is the sample
        # followed by the constant bounds (index >= k).
        constants: list[float] = []
        small: list[int] = []
        large: list[int] = []

        def constant(value: float) -> int:
            constants.append(value)
            return k + len(constants) - 1

        for j, i in enumerate(free):
            follows_free = j + 1 < k and free[j + 1] == i + 1
            if not (j > 0 and free[j - 1] == i - 1):  # first of its block
                small.append(j)
                large.append(constant(high[i]))
            small.append(j + 1 if follows_free else constant(low[i]))
            large.append(j)
        small_idx, large_idx = np.array(small), np.array(large)

        rng = np.random.default_rng(seed)
        points = np.tile(Computation._start(free, low, high, remaining), (CHAINS, 1))
        bounds = np.tile(np.array(constants), (CHAINS, 1))
        zeros = np.zeros_like(bounds)
        label_shaped = Computation._label_directions(free, low, high, remaining, rng)
        shape: np.ndarray | None = None

        def step() -> None:
            direction = label_shaped() if shape is None else rng.standard_normal((CHAINS, k)) @ shape
            direction -= direction.mean(axis=1, keepdims=True)  # keeps the sum
            extended = np.concatenate([points, bounds], axis=1)
            moves = np.concatenate([direction, zeros], axis=1)
            slack = np.maximum(extended[:, large_idx] - extended[:, small_idx], 0.0)
            speed = moves[:, small_idx] - moves[:, large_idx]
            with np.errstate(divide="ignore", invalid="ignore"):
                limit = slack / speed
            upper = np.where(speed > 0, limit, np.inf).min(axis=1)
            lower = np.where(speed < 0, limit, -np.inf).max(axis=1)
            upper = np.where(np.isfinite(upper), upper, 0.0)
            lower = np.where(np.isfinite(lower), lower, 0.0)
            if pull is not None:
                contents, goal = pull
                slope = direction @ contents
                curvature = np.maximum((slope**2).sum(axis=1), 1e-300)
                centre = ((goal - points @ contents) * slope).sum(axis=1) / curvature
                reach = np.sqrt(centre**2 + 2 * rng.standard_exponential(CHAINS) / curvature)
                lower = np.maximum(lower, centre - reach)
                upper = np.minimum(upper, centre + reach)
            length = lower + (upper - lower) * rng.random(CHAINS)
            points[:] += length[:, None] * direction

        burn_in = 40 + max(4 * k, k * k // 5)
        for _ in range(ADAPTATION_ROUNDS):
            for _ in range(burn_in):
                step()
            covariance = np.atleast_2d(np.cov(points, rowvar=False))
            eigenvalues, eigenvectors = np.linalg.eigh(covariance)
            floor = max(eigenvalues.max(), 1e-12) * 1e-6
            shape = (eigenvectors * np.sqrt(np.maximum(eigenvalues, floor))).T

        for _ in range(burn_in):
            step()
        samples = []
        spacing = max(4, k // 2)
        for _ in range(SNAPSHOTS):
            for _ in range(spacing):
                step()
            samples.append(points.copy())
        return np.concatenate(samples)
