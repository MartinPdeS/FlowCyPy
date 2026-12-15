"""
Which differences between two presets come from the optics?
===========================================================

Compare the same simulated beads through two collection presets. Use the known
arrival times to measure peak voltage before triggering.

These models share reference fluidics and electronics. Both use 20 mW at 488 nm with
optical noise disabled.
"""

import matplotlib.pyplot as plt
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

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)


for i, name in enumerate(["FACSCanto II", "NanoAnalyzer"]):
    left.semilogy(sizes, powers[i], "o-", label=name)
left.set(title="Optical collection", ylabel="Median side scatter (pW)", xlabel="Bead diameter (nm)")
left.legend(frameon=False)
right.plot(sizes, np.divide(*powers), "-o", label="Optical power")
right.scatter(
    sizes,
    np.divide(*voltages),
    s=80,
    facecolors="none",
    edgecolors=colors[1],
    lw=1.6,
    label="Peak voltage",
    zorder=3,
)
right.set(
    title="Does the ratio survive amplification?",
    ylabel="FACSCanto II / NanoAnalyzer",
    xlabel="Bead diameter (nm)",
)
right.legend(frameon=False)
plt.show()
