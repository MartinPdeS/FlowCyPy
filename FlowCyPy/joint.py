"""Correlated, empirical and mixed particle distributions with explicit column units."""

from dataclasses import dataclass
import numpy as np
from .units import ureg


@dataclass(frozen=True, kw_only=True)
class JointDistribution:
    """Draw rows in named physical units with optional joint truncation.

    Parameters
    ----------
    names, units : tuples
        Property names and their physical units, in matrix order.
    mean, covariance : arrays, optional
        Gaussian parameters expressed in the supplied units and their products.
    observations : matrix, optional
        Empirical rows resampled with replacement instead of Gaussian sampling.
    components, weights : sequences, optional
        Mixture distributions with identical column definitions and their probabilities.
    bounds : sequence, optional
        Lower and upper bounds per column. Truncation conditions the distribution
        without reducing the population concentration.
    """

    names: tuple
    units: tuple
    mean: object = None
    covariance: object = None
    observations: object = None
    components: tuple = ()
    weights: object = None
    bounds: object = None

    def __post_init__(self):
        for name in ("names", "units", "components"):
            object.__setattr__(self, name, tuple(getattr(self, name)))
        size = len(self.names)
        if not size or len(self.units) != size or len(set(self.names)) != size:
            raise ValueError("Provide unique names and matching units.")
        for unit in self.units:
            ureg.Unit(unit)
        for name in ("mean", "covariance", "observations", "weights", "bounds"):
            value = getattr(self, name)
            if value is not None:
                array = np.array(value, dtype=float, copy=True)
                if not np.isfinite(array).all():
                    raise ValueError("Expected finite parameters.")
                array.flags.writeable = False
                object.__setattr__(self, name, array)
        if sum((self.mean is not None, self.observations is not None, bool(self.components))) != 1:
            raise ValueError("Choose Gaussian, empirical or mixture sampling.")
        if (self.mean is None) != (self.covariance is None):
            raise ValueError("Supply both mean and covariance.")
        if self.mean is not None:
            c = self.covariance
            if self.mean.shape != (size,) or c.shape != (size, size) or not np.allclose(c, c.T, atol=0) or np.linalg.eigvalsh(c).min() < 0:
                raise ValueError("Expected a symmetric positive semidefinite covariance.")
        if self.observations is not None and (self.observations.ndim != 2 or self.observations.shape[1] != size or not len(self.observations)):
            raise ValueError("Expected one or more complete observations.")
        if any((item.names, item.units) != (self.names, self.units) for item in self.components):
            raise ValueError("Mixture columns and units must agree.")
        if self.weights is not None:
            count = len(self.components) if self.components else len(self.observations) if self.observations is not None else 0
            if self.weights.shape != (count,) or np.any(self.weights < 0) or not np.isclose(self.weights.sum(), 1, rtol=1e-10):
                raise ValueError("Expected one normalized weight per component or observation.")
        if self.bounds is not None and (self.bounds.shape != (size, 2) or np.any(self.bounds[:, 0] > self.bounds[:, 1])):
            raise ValueError("Invalid column bounds.")

    @classmethod
    def from_grid(cls, *, names, units, axes, weights):
        """Sample discrete grid points from nonnegative cell masses in axis order.

        Supply numeric coordinates in the given units. Convert a density to
        cell masses first if grid spacing varies.
        """
        coordinates = [np.asarray(axis, dtype=float) for axis in axes]
        masses = np.asarray(weights, dtype=float)
        if not coordinates or any(axis.ndim != 1 for axis in coordinates) or masses.shape != tuple(len(axis) for axis in coordinates):
            raise ValueError("Provide one cell mass per coordinate combination.")
        total = masses.sum()
        if not np.isfinite(total) or total <= 0 or np.any(masses < 0):
            raise ValueError("Cell masses must be finite and nonnegative with positive sum.")
        points = np.stack(np.meshgrid(*coordinates, indexing="ij"), axis=-1).reshape(-1, len(coordinates))
        return cls(names=names, units=units, observations=points, weights=masses.ravel() / total)

    def sample(self, *, count, seed=None):
        """Return a dictionary of aligned quantity vectors of length count."""
        rng = np.random.default_rng(seed)
        result = np.empty((count, len(self.names)))
        offset = 0
        for _ in range(256):
            if offset == count:
                return {name: result[:, i] * ureg.Unit(unit) for i, (name, unit) in enumerate(zip(self.names, self.units, strict=True))}
            n = count - offset
            if self.components:
                choices = rng.choice(len(self.components), n, p=self.weights)
                values = np.empty((n, len(self.names)))
                for index, component in enumerate(self.components):
                    selected = choices == index
                    batch = component.sample(count=int(selected.sum()), seed=rng)
                    values[selected] = np.column_stack([batch[key].magnitude for key in self.names])
            elif self.observations is not None:
                values = self.observations[rng.choice(len(self.observations), n, p=self.weights)]
            else:
                values = rng.multivariate_normal(self.mean, self.covariance, n, check_valid="raise")
            valid = np.ones(n, dtype=bool)
            if self.bounds is not None:
                valid &= ((values >= self.bounds[:, 0]) & (values <= self.bounds[:, 1])).all(axis=1)
            for i, name in enumerate(self.names):
                if name in {"Diameter", "RefractiveIndex", "MediumRefractiveIndex", "CoreDiameter", "CoreRefractiveIndex", "ShellRefractiveIndex", "ShellThickness"}:
                    valid &= values[:, i] > 0
            result[offset : offset + valid.sum()] = values[valid]
            offset += int(valid.sum())
        raise ValueError("Truncation rejected too many draws. Check the physical domain.")
