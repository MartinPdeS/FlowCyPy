"""
Create a distribution of particle diameters
===========================================

Compare a fixed diameter and a bounded distribution at the same mean. Inspect the
sampled values before acquisition.

Compare individual optical responses before any trigger selection. Particle position
varies even at a fixed diameter.
"""

from FlowCyPy.plotting import panels
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.fluidics import distributions


fixed = distributions.Delta(100 * ureg.nm)

spread = distributions.Normal(
    mean=100 * ureg.nm, standard_deviation=6 * ureg.nm, low_cutoff=70 * ureg.nm
)

samples = []

for size in [fixed, spread]:
    instrument = facs_canto(optical_power=200 * ureg.mW)

    beads = microbeads(
        name="Beads", diameter=size, refractive_index=1.39, concentration=1e8 * ureg.particle / ureg.mL
    )
    instrument.fluidics.scatterer_collection.add_population(beads)

    block = instrument.acquire(run_time=5 * ureg.ms, random_state=11).event_collection[0]
    samples.append((block["Diameter"].m_as("nm"), block["forward"].m_as("pW")))

# %%
# Check whether a broad signal is possible even for identical particles.

figure, (left, right) = panels(rows=1, columns=2)

for axis, values, title, unit in zip(
    (left, right),
    zip(*samples),
    ("Input size", "Collected optical power"),
    ("Diameter (nm)", "Forward power (pW)"),
    strict=True,
):
    for series, label in zip(values, ("Fixed", "6 nm spread"), strict=True):
        axis.series(np.sort(series), np.arange(1, len(series) + 1) / len(series), name=label, shape="hv")

    axis.axes(title=title, xlabel=unit, ylabel="Cumulative fraction")

figure.show()
