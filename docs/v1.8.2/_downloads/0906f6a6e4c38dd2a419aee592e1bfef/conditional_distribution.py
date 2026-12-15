"""
Check the sampled diameter distribution
=======================================

Draw from a bounded distribution. Calculate the expected conditional cumulative
probability independently.

The preset uses a Rosin–Rammler scale of 70 nm and shape 20. The
Dvoretzky–Kiefer–Wolfowitz band assumes independent draws from a specified
distribution.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples import vesicles


def sample_events(*, population, duration=5, seed=42):
    """Draw one event block for a population over duration in ms using the supplied seed."""
    instrument = facs_canto()
    instrument.fluidics.scatterer_collection.add_population(population)
    events = instrument.fluidics.generate_event_collection(
        run_time=duration * ureg.ms, sampling_rate=10 * ureg.MHz, random_state=seed
    )
    return events[0]


unit = ureg.particle / ureg.mL
sample = vesicles.exosome(
    concentration=1e9 * unit, minimum_diameter=65 * ureg.nm, maximum_diameter=72 * ureg.nm
)
sizes = np.sort(sample_events(population=sample)["Diameter"].m_as("nm"))
lower, upper = 1 - np.exp(-((np.array([65.0, 72.0]) / 70) ** 20))
expected = (1 - np.exp(-((sizes / 70) ** 20)) - lower) / (upper - lower)
empirical = np.arange(1, len(sizes) + 1) / len(sizes)
assert sizes.min() >= 65 and sizes.max() <= 72
np.testing.assert_allclose(
    sample.get_effective_concentration().m_as(unit) / 1e9, upper - lower, rtol=1e-8
)
bound = np.sqrt(np.log(200) / (2 * len(sizes)))

# %%
# Check both support limits and the retained fraction using independent draws.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

left.step(sizes, empirical, label="Sample", where="post")
left.plot(sizes, expected, ls="--", label="Conditional CDF")
left.set(title=f"{len(sizes):,} draws", xlabel="Diameter (nm)", ylabel="Cumulative fraction")
left.legend(frameon=False)
right.axhspan(-bound, bound, alpha=0.15, label="99% DKW band")
right.plot(sizes, empirical - expected, lw=1)
right.set(title="Sampling discrepancy", xlabel="Diameter (nm)", ylabel="Empirical minus analytic CDF")
right.legend(frameon=False)

plt.show()
