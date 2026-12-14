"""
Mix a platelet preset with cellular debris
==========================================

Inspect the two built-in sphere approximations and combine them at a stated ratio.

Both presets represent spherical scatterers. The comparison omits cell shape,
activation and internal structures.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples import cells


instrument = facs_canto()
for preset in (cells.platelet, cells.cellular_debris):
    particle = preset(concentration=1e8 * ureg.particle / ureg.mL)
    instrument.fluidics.scatterer_collection.add_population(particle)
blocks = instrument.acquire(run_time=3 * ureg.ms, random_state=17).event_collection

# %%
# Record where the spherical approximation limits interpretation.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

for block in blocks:
    left.hist(
        block["Diameter"].m_as("um"), bins=np.linspace(1, 4, 36), histtype="step", lw=2, label=block.name
    )
    right.scatter(
        block["Diameter"].m_as("um"), block["forward"].m_as("uW"), alpha=0.4, s=13, label=block.name
    )
left.set(title="Equal stock concentrations", xlabel="Diameter (µm)", ylabel="Particles per bin")
left.legend(frameon=False)
right.set(title="Size and optical response", xlabel="Diameter (µm)", ylabel="Forward power (µW)")

plt.show()
