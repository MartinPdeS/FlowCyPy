"""
Mix a platelet preset with cellular debris
==========================================

Inspect the two built-in sphere approximations and combine them at a stated ratio.

Both presets represent spherical scatterers. The comparison omits cell shape,
activation and internal structures.
"""

from FlowCyPy.plotting import panels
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

figure, (left, right) = panels(rows=1, columns=2)

for block in blocks:
    counts, edges = np.histogram(block["Diameter"].m_as("um"), bins=np.linspace(1, 4, 36))
    left.series(edges, np.r_[counts, counts[-1]], shape="hv", name=block.name)
    right.series(
        block["Diameter"].m_as("um"),
        block["forward"].m_as("uW"),
        mode="markers",
        name=block.name,
        size=4.9,
        opacity=0.4,
    )
left.axes(title="Equal stock concentrations", xlabel="Diameter (µm)", ylabel="Particles per bin")
right.axes(title="Size and optical response", xlabel="Diameter (µm)", ylabel="Forward power (µW)")

figure.show()
