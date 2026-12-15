"""
Which differences between two presets come from the optics?
===========================================================

Compare the same simulated beads through two collection presets. Use the known
arrival times to measure peak voltage before triggering.

These models share reference fluidics and electronics. Both use 20 mW at 488 nm with
optical noise disabled.
"""

from FlowCyPy.plotting import panels, COLORS as colors
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto_ii
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.systems.nanofcm import nanoanalyzer


sizes = [80, 100, 150, 200, 250, 300]
powers = []
voltages = []
for factory in (facs_canto_ii, nanoanalyzer):
    optical = []
    electrical = []
    for size in sizes:
        instrument = factory(optical_power=20 * ureg.mW)
        source = instrument.opto_electronics.source
        source.include_shot_noise = False
        source.include_rin_noise = False
        sample = microbeads(
            name="Beads",
            diameter=size * ureg.nm,
            refractive_index=1.59,
            concentration=1e7 * ureg.particle / ureg.mL,
        )
        instrument.fluidics.scatterer_collection.add_population(sample)
        record = instrument.acquire(run_time=2 * ureg.ms, random_state=42)
        block = record.event_collection[0]
        optical.append(np.median(block.get_quantity("SSC").m_as("pW")))
        trace = record.signal.analog
        time = trace["Time"].m_as("us")
        signal = trace["SSC"].m_as("uV")
        electrical.append(
            np.median([signal[abs(time - t) < 2].max() for t in block.get_quantity("Time").m_as("us")])
        )
    powers.append(optical)
    voltages.append(electrical)

# %%
# Attribute changes to the modeled components. Avoid ranking commercial instruments from
# presets.

figure, (left, right) = panels(rows=1, columns=2)


for i, name in enumerate(["FACSCanto II", "NanoAnalyzer"]):
    left.axes(yscale="log")
    left.series(sizes, powers[i], mode="lines+markers", name=name, symbol="circle")
left.axes(title="Optical collection", ylabel="Median side scatter (pW)", xlabel="Bead diameter (nm)")
right.series(sizes, np.divide(*powers), mode="lines+markers", name="Optical power", symbol="circle")
right.series(
    sizes,
    np.divide(*voltages),
    mode="markers",
    name="Peak voltage",
    color=colors[1],
    symbol="circle-open",
    size=12.1,
    width=1.6,
)
right.axes(
    title="Does the ratio survive amplification?",
    ylabel="FACSCanto II / NanoAnalyzer",
    xlabel="Bead diameter (nm)",
)
figure.show()
