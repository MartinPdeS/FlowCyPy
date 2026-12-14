"""
Prepare a serial dilution
=========================

Make fresh samples from one stock specification and calculate each dilution factor.
Keep acquisition time fixed.

The count scale is linear below one particle and logarithmic above it. Fresh stock
avoids accidental repeated dilution.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads


factors = np.array([1, 2, 4, 8, 16, 32, 64, 128])
duration = 2 * ureg.ms
counts = []
for factor in factors:
    instrument = facs_canto()
    stock = instrument.fluidics.scatterer_collection
    for size, density in [(90, 1e8), (110, 1e7)]:
        beads = microbeads(
            name=f"{size} nm",
            diameter=size * ureg.nm,
            refractive_index=1.39,
            concentration=density * ureg.particle / ureg.mL,
        )
        stock.add_population(beads)
    stock.dilute(factor=int(factor))
    collection = instrument.fluidics.generate_event_collection(
        run_time=duration, sampling_rate=10 * ureg.MHz, random_state=10
    )
    counts.append([len(block) for block in collection])
volume = (instrument.fluidics.flow_cell.sample.volume_flow * duration).m_as("mL")

# %%
# Check that each concentration reflects the intended cumulative dilution.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

for axis, values, density in zip((left, right), np.array(counts).T, [1e8, 1e7], strict=True):
    axis.plot(factors, volume * density / factors, ls="--", label="Expected")
    axis.scatter(factors, values, color=colors[1], label="Generated")
    axis.set_xscale("log", base=2)
    axis.set_yscale("symlog", linthresh=1)
    axis.set(
        title=f"Stock · {density:.0e} particles/mL", xlabel="Dilution factor", ylabel="Particles in 2 ms"
    )
right.legend(frameon=False)

plt.show()
