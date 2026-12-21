"""
Follow particles through the flow cell
======================================

Use the preset flow rates to sample transverse coordinates and velocities.

The preset uses a rectangular flow cell. Estimate crossing times for a 20 µm path at
the sampled axial speeds. This geometric duration is distinct from measured pulse
width.
"""

from FlowCyPy.plotting import panels
from FlowCyPy.plotting.distributions import histogram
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
    concentration=3e8 * ureg.particle / ureg.mL,
)
instrument.fluidics.scatterer_collection.add_population(sample)

collection = instrument.fluidics.generate_event_collection(
    run_time=10 * ureg.ms, sampling_rate=10 * ureg.MHz, random_state=51
)

particles = collection[0]
velocity = particles["Velocity"].m_as("m/s")
crossing = 20 / velocity

# %%
# Locate the fastest particles and relate speed to pulse duration.

figure, (left, right) = panels(rows=1, columns=2)

points = left.series(
    particles["x"].m_as("um"),
    particles["y"].m_as("um"),
    mode="markers",
    color=velocity,
    size=3.8,
    colorscale="viridis",
)
points.update(marker_colorbar_title="Speed (m/s)")
left.axes(title="Focused sample", xlabel="x (µm)", ylabel="y (µm)", aspect="equal")
right.add(histogram(values=crossing, edges=np.histogram_bin_edges(crossing, bins=32), showlegend=False))
right.axes(title=f"{len(crossing):,} trajectories", xlabel="Time across 20 µm (µs)", ylabel="Particles")

figure.show()
