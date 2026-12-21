"""
Prepare a serial dilution
=========================

Make fresh samples from one stock specification and calculate each dilution factor.
Keep acquisition time fixed.

The count scale is linear below one particle and logarithmic above it. Fresh stock
avoids accidental repeated dilution.
"""

from FlowCyPy.plotting import panels, COLORS as colors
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

    small_beads = microbeads(
        name="90 nm",
        diameter=90 * ureg.nm,
        refractive_index=1.39,
        concentration=1e8 * ureg.particle / ureg.mL,
    )

    large_beads = microbeads(
        name="110 nm",
        diameter=110 * ureg.nm,
        refractive_index=1.39,
        concentration=1e7 * ureg.particle / ureg.mL,
    )
    stock.add_population(small_beads, large_beads)
    stock.dilute(factor=int(factor))
    collection = instrument.fluidics.generate_event_collection(
        run_time=duration, sampling_rate=10 * ureg.MHz, random_state=10
    )
    counts.append([len(block) for block in collection])

volume = (instrument.fluidics.flow_cell.sample.volume_flow * duration).m_as("mL")

# %%
# Check that each concentration reflects the intended cumulative dilution.

figure, (left, right) = panels(rows=1, columns=2)

for axis, values, density in zip((left, right), np.array(counts).T, [1e8, 1e7], strict=True):
    axis.series(factors, volume * density / factors, name="Expected", dash="dash")
    axis.series(factors, values, mode="markers", name="Generated", color=colors[1])
    axis.axes(xscale="log")
    axis.signed_scale(axis="y", cofactor=1, ticks=[0, 1, 10, 100, 1000, 10000])
    axis.axes(
        title=f"Stock · {density:.0e} particles/mL", xlabel="Dilution factor", ylabel="Particles in 2 ms"
    )

figure.show()
