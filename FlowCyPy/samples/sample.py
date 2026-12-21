"""Named population mixtures for repeated acquisition."""

from dataclasses import dataclass, field
from types import MappingProxyType
import numpy as np
from ..units import ureg


@dataclass(frozen=True, kw_only=True)
class Sample:
    """A mixture of named populations. Optional medium index overrides sampled media for this experiment."""

    populations: tuple
    medium_refractive_index: float | None = None

    joint: dict = field(default_factory=dict)

    def __post_init__(self):
        object.__setattr__(self, "joint", MappingProxyType(dict(self.joint)))
        if not set(self.joint).issubset({p.name for p in self.populations}):
            raise ValueError("Joint distributions require known population names.")
        object.__setattr__(self, "populations", tuple(self.populations))
        names = [population.name for population in self.populations]
        if not names or len(set(names)) != len(names) or not all(name.strip() for name in names):
            raise ValueError("Provide at least one population with distinct nonempty names.")
        if self.medium_refractive_index is not None and not 0 < self.medium_refractive_index < np.inf:
            raise ValueError("Expected a finite positive medium index.")

    @property
    def total_concentration(self):
        """Return effective concentration after distribution cutoffs in particles per liter."""
        return sum(population.get_effective_concentration() for population in self.populations).to("particle/liter")

    @property
    def abundance(self):
        """Return a mapping of population names to effective number fractions."""
        total = self.total_concentration
        if not total.magnitude > 0:
            raise ValueError("Abundance is undefined for a zero concentration.")
        return {population.name: float(population.get_effective_concentration() / total) for population in self.populations}

    @property
    def plot(self):
        """Return Plotly diagnostics for this component."""
        from FlowCyPy.plotting.components import SamplePlots

        return SamplePlots(sample=self)

    def _draw_population(self, *, index, count, seed):
        """Draw aligned property columns for acquisition and sample diagnostics."""
        population = self.populations[index]
        if seed is not None:
            population.seed(value=int(seed) + 1009 * index)
        columns = population.sample(number_of_samples=count) if count else {}
        if count and population.name in self.joint:
            distribution = self.joint[population.name]
            values = distribution.sample(count=count, seed=np.random.SeedSequence([seed, index, 43]) if seed is not None else None)
            for name, value in values.items():
                if name not in columns:
                    raise ValueError(f"Unknown joint property {name}.")
                columns[name] = value.to(columns[name].units)
        if self.medium_refractive_index is not None and count:
            columns["MediumRefractiveIndex"] = np.full(count, self.medium_refractive_index) * ureg.RIU
        return columns

    def dilute(self, *, factor):
        """Divide concentrations in place. Shared native populations also reflect this dilution."""
        if not 0 < factor < np.inf:
            raise ValueError("Expected a finite positive dilution factor.")
        for population in self.populations:
            population.dilute(dilution_factor=factor)


def EV(*, concentration=1 * ureg.particle / ureg.mL, **settings):
    """Build the existing illustrative exosome sphere preset under the name EV."""
    from .vesicles import exosome

    return exosome(concentration=concentration, name="EV", **settings)
