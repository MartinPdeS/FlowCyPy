"""
Check a stock concentration before acquisition
==============================================

Calculate expected particles for each component from concentration and sample volume.
Flag populations rounded to zero.

The explicit sampler rounds expected counts. An expected count below half a particle
produces an empty block.
"""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads


instrument = facs_canto(
    optical_power=200 * ureg.mW,
    threshold=0.4 * ureg.nV,
    background_power=0.1 * ureg.nW,
    include_rin_noise=False,
)

densities = np.array([1e4, 1e5, 1e6, 1e7, 1e8])
for density in densities:
    beads = microbeads(
        name=f"{density:.0e}",
        diameter=120 * ureg.nm,
        refractive_index=1.4,
        concentration=density * ureg.particle / ureg.mL,
    )
    instrument.fluidics.scatterer_collection.add_population(beads)
duration = 2 * ureg.ms
volume = (instrument.fluidics.flow_cell.sample.volume_flow * duration).m_as("mL")
blocks = instrument.fluidics.generate_event_collection(
    run_time=duration, sampling_rate=10 * ureg.MHz, random_state=42
)
generated = np.array([len(block) for block in blocks])
print(pd.DataFrame({"Stock / mL": densities, "Expected": densities * volume, "Generated": generated}))

# %%
# Use this before interpreting an empty rare-population gate.

figure, axis = plt.subplots(figsize=(7, 3.8), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

axis.scatter(
    densities,
    densities * volume,
    marker="o",
    facecolors="none",
    edgecolors=colors[0],
    s=90,
    label="Expected",
)
axis.scatter(densities, generated, marker="x", c=colors[1], label="Generated")
axis.set_yscale("symlog", linthresh=1)
axis.set(
    xscale="log",
    xlabel="Stock concentration (particles/mL)",
    ylabel="Particle count",
    title=f"Sample volume · {volume * 1e6:g} nL",
)
axis.legend(frameon=False)

plt.show()
