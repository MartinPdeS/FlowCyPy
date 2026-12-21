"""
Check the sampled diameter distribution
=======================================

Draw from a bounded distribution. Calculate the expected conditional cumulative
probability independently.

The preset uses a Rosin–Rammler scale of 70 nm and shape 20. The
Dvoretzky–Kiefer–Wolfowitz band assumes independent draws from a specified
distribution.
"""

from FlowCyPy.plotting import panels
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples import vesicles

unit = ureg.particle / ureg.mL

sample = vesicles.exosome(
    concentration=1e9 * unit, minimum_diameter=65 * ureg.nm, maximum_diameter=72 * ureg.nm
)

instrument = facs_canto()
instrument.fluidics.scatterer_collection.add_population(sample)
events = instrument.fluidics.generate_event_collection(
    run_time=5 * ureg.ms, sampling_rate=10 * ureg.MHz, random_state=42
)

sizes = np.sort(events[0]["Diameter"].m_as("nm"))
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

figure, (left, right) = panels(rows=1, columns=2)

left.series(sizes, empirical, name="Sample", shape="hv")
left.series(sizes, expected, name="Conditional CDF", dash="dash")
left.axes(title=f"{len(sizes):,} draws", xlabel="Diameter (nm)", ylabel="Cumulative fraction")
right.reference(axis="y", start=-bound, stop=bound, opacity=0.15, name="99% DKW band")
right.series(sizes, empirical - expected, width=1)
right.axes(
    title="Sampling discrepancy", xlabel="Diameter (nm)", ylabel="Empirical minus analytic CDF"
)

figure.show()
