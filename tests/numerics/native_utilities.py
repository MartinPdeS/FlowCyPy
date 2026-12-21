"""Independent checks for interpolation, density and event matching."""

from itertools import product
import numpy as np
import pytest
from FlowCyPy._utils import _bilinear, _match
from FlowCyPy.plotting.distributions import _density


def test_nonuniform_response_grid():
    """Recover a bilinear surface at interior points and closed boundaries."""
    x = np.array([-1, 0, 3])
    y = np.array([0, 2, 9, 10])
    horizontal, vertical = np.meshgrid(x, y, indexing="ij")
    values = np.stack([horizontal * vertical, 2 * horizontal - vertical], axis=-1)
    points = np.array([[-1, 0], [3, 10], [0.4, 7], [0, 9]])[::-1]
    result = _bilinear(x, y, values, points)
    first, second = points.T
    np.testing.assert_allclose(result, np.column_stack([first * second, 2 * first - second]))
    assert _bilinear(x, y, values, points[:0]).shape == (0, 2)
    with pytest.raises(ValueError):
        _bilinear(x, y, values, [[0, 11]])
    with pytest.raises(ValueError):
        _bilinear(x[::-1], y, values, points)


def test_weighted_density():
    """Two samples give unbiased variance 2 and effective size 1.6."""
    points = np.array([0, 1, 2, 3])
    width = np.sqrt(2) * 1.6 ** (-1 / 5)
    expected = 0.25 * np.exp(-0.5 * (points / width) ** 2) + 0.75 * np.exp(-0.5 * ((points - 2) / width) ** 2)
    observed = _density(samples=[0, 2], points=points, weights=[1, 3])
    np.testing.assert_allclose(observed, expected / (width * np.sqrt(2 * np.pi)), rtol=1e-13)
    with pytest.raises(ValueError):
        _density(samples=[0, 2], points=points, weights=[1, -1])


def test_correlated_density():
    """A nonsingular coordinate change scales density by the inverse Jacobian."""
    samples = np.array([[0, -1, 2, 1], [1, 3, 4, 0]])
    transform = np.array([[2, 1], [1, 3]])
    points = samples[:, ::-1] + 0.4
    expected = _density(samples=samples, points=points, bandwidth_adjust=0.8)
    actual = _density(samples=transform @ samples, points=transform @ points, bandwidth_adjust=0.8)
    np.testing.assert_allclose(actual, expected / 5, rtol=1e-12)


def test_sparse_assignment_exhaustive():
    """Check all legal matches for small graphs including ties and isolated peaks."""
    generator = np.random.default_rng(515)
    for _ in range(50):
        costs = generator.integers(0, 11, size=(5, 4)) / 10
        allowed = generator.random(costs.shape) < 0.45
        rows, events = np.nonzero(allowed)
        offsets = np.r_[0, allowed.sum(axis=1).cumsum()]
        assignment = _match(offsets, events, costs[rows, events], 4)
        matched = np.flatnonzero(assignment >= 0)
        assert np.unique(assignment[matched]).size == len(matched)
        assert allowed[matched, assignment[matched]].all()
        best = (0, 0.0)
        for option in product(*[[-1, *np.flatnonzero(row)] for row in allowed]):
            selected = [(row, event) for row, event in enumerate(option) if event >= 0]
            if len({event for _, event in selected}) == len(selected):
                best = min(best, (-len(selected), sum(costs[pair] for pair in selected)))
        assert -len(matched) == best[0]
        assert costs[matched, assignment[matched]].sum() == pytest.approx(best[1])
    np.testing.assert_array_equal(_match([0, 0, 0], [], [], 0), [-1, -1])
    with pytest.raises(ValueError):
        _match([0, 1], [1], [0.0], 1)
