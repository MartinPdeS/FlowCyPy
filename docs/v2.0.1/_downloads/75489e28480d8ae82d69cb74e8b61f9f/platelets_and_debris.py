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
platelets = cells.platelet(concentration=1e8 * ureg.particle / ureg.mL)
debris = cells.cellular_debris(concentration=1e8 * ureg.particle / ureg.mL)
instrument.fluidics.scatterer_collection.add_population(platelets, debris)

blocks = instrument.acquire(run_time=3 * ureg.ms, random_state=17).event_collection

# %%
# Record where the spherical approximation limits interpretation.

figure, (left, right) = panels(rows=1, columns=2)

blocks.convert_units({"Diameter": ureg.um, "forward": ureg.uW})
blocks.plot(
    x="Diameter", bins=np.linspace(1, 4, 36), panel=left, title="Equal stock concentrations"
)
blocks.plot(
    x="Diameter",
    y="forward",
    panel=right,
    title="Size and optical response",
    scatter_size=5,
    scatter_alpha=0.4,
)
figure.update_traces(showlegend=False, row=1, col=2)
figure.update_layout(barmode="overlay")
figure.update_traces(opacity=0.65, selector=dict(type="bar"))

figure.show()
