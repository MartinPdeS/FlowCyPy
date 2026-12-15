"""
Repeat an experiment with a random seed
=======================================

Run twice with the same seed, then repeat with different seeds. Keep the build and
worker count fixed.

The repeated run is checked peak by peak. Repeated seeds require
the same native build and worker count.
"""

import matplotlib.pyplot as plt
import numpy as np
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
    concentration=2e7 * ureg.particle / ureg.mL,
)
instrument.fluidics.scatterer_collection.add_population(sample)

# Lock the ADC scale before comparing heights between acquisitions.
digitizer = instrument.opto_electronics.digitizer
digitizer.use_auto_range = False
for channel in ("forward", "side"):
    digitizer.set_channel_voltage_range(channel, -5 * ureg.nV, 15 * ureg.nV)
heights = []
for seed in [42, 42, *range(43, 54)]:
    result = instrument.run(run_time=3 * ureg.ms, random_state=seed)
    heights.append(result.peaks.xs("forward", level="Detector")["Height"].to_numpy())
np.testing.assert_array_equal(heights[0], heights[1])

# %%
# Separate repeatability of a run from variation between runs.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)


# Plot each peak in acquisition order. The open circles show the replay.
window = np.arange(1, len(heights[0]) + 1)
left.plot(window, heights[0], color=colors[0], lw=1, marker=".", label="Seed 42")
left.scatter(window, heights[1], facecolors="none", edgecolors=colors[1], s=28, label="Replay")
left.set(
    title=f"All {len(window)} heights reproduced",
    xlabel="Window number",
    ylabel="Forward height (counts)",
)
left.legend(frameon=False)
for seed, values in enumerate(heights[1:], start=42):
    low, median, high = np.percentile(values, [10, 50, 90])
    right.vlines(seed, low, high, color=colors[0], alpha=0.55, lw=3)
    right.scatter(seed, median, color=colors[1], zorder=3)
right.set(
    title="Median and central 80% by run",
    xlabel="Random seed",
    ylabel="Forward height (counts)",
    xticks=range(42, 54, 2),
)
plt.show()
