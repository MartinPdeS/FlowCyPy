"""
Choose physical units and a sample volume
=========================================

Specify particle concentration, sample flow and duration with units. Calculate the
expected sample volume before running.

FlowCyPy rounds explicit population counts per run. These steps show rounding at
small sample volumes.
"""

from FlowCyPy.plotting import panels
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads


instrument = facs_canto(
    optical_power=200 * ureg.mW,
    threshold=0.4 * ureg.nV,
    background_power=0.1 * ureg.nW,
    include_rin_noise=False,
)

sample = microbeads(
    name="Reference",
    diameter=100 * ureg.nm,
    refractive_index=1.39,
    concentration=2e7 * ureg.particle / ureg.mL,
)
instrument.fluidics.scatterer_collection.add_population(sample)

durations = np.arange(1, 101, 3) * ureg.us
rate = instrument.fluidics.flow_cell.sample.volume_flow
volume = (durations * rate).m_as("nL")
expected = (durations * rate * sample.concentration).m_as("particle")
counts = []

for duration in durations:
    blocks = instrument.fluidics.generate_event_collection(
        run_time=duration, sampling_rate=10 * ureg.MHz, random_state=42
    )
    counts.append(len(blocks[0]))

np.testing.assert_allclose(
    (durations * rate.to("mL/s") * sample.concentration).m_as("particle"), expected
)

# %%
# Repeat in µL and mL and check identical predictions.

figure, (axis,) = panels(rows=1, columns=1)

axis.series(volume, expected, name="Volume × concentration", dash="dash")
axis.series(volume, counts, name="Generated arrivals", shape="hvh")
axis.axes(xlabel="Sample volume (nL)", ylabel="Particles", title="Small samples have integer counts")

figure.show()
