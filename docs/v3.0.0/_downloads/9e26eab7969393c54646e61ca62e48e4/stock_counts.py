"""
Check a stock concentration before acquisition
==============================================

Calculate expected particles for each component from concentration and sample volume.
Flag populations rounded to zero.

The explicit sampler rounds expected counts. An expected count below half a particle
produces an empty block.
"""

from FlowCyPy.plotting import panels, COLORS as colors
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

figure, (axis,) = panels(rows=1, columns=1)

axis.series(
    densities,
    densities * volume,
    mode="markers",
    name="Expected",
    color=colors[0],
    symbol="circle-open",
    size=12.8,
)
axis.series(densities, generated, mode="markers", name="Generated", color=colors[1], symbol="x")
axis.signed_scale(axis="y", cofactor=1, ticks=[0, 1, 10, 100, 1000, 10000])
axis.axes(
    xscale="log",
    xlabel="Stock concentration (particles/mL)",
    ylabel="Particle count",
    title=f"Sample volume · {volume * 1000000.0:g} nL",
)

figure.show()
