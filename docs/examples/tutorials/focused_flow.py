"""
Follow particles through the flow cell
======================================

Use the preset flow rates to sample transverse coordinates and velocities.

The preset uses a rectangular flow cell. Estimate crossing times for a 20 µm path at
the sampled axial speeds. This geometric duration is distinct from measured pulse
width.
"""

import matplotlib.pyplot as plt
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

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

points = left.scatter(
    particles["x"].m_as("um"), particles["y"].m_as("um"), c=velocity, s=8, cmap="viridis"
)
figure.colorbar(points, ax=left, label="Speed (m/s)")
left.set(title="Focused sample", xlabel="x (µm)", ylabel="y (µm)", aspect="equal")
right.hist(crossing, bins=32, edgecolor="white")
right.set(title=f"{len(crossing):,} trajectories", xlabel="Time across 20 µm (µs)", ylabel="Particles")

plt.show()
