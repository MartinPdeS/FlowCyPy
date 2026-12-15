"""
Can dual positivity arise from coincident single-positive particles?
====================================================================

Count time bins containing both colors in a simulated stream of single-positive
beads.

Green and orange denote mutually exclusive particle identities. Assume perfect color
detection and fixed time bins. This isolates coincidence before spillover, waveform
processing or threshold losses.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads


rates = [1, 5, 10, 20, 40, 80]
windows = [1, 3, 6]
fractions = []
for rate in rates:
    instrument = facs_canto()
    for name in ["Green", "Orange"]:
        population = microbeads(
            name=name,
            diameter=300 * ureg.nm,
            refractive_index=1.59,
            concentration=rate * 5e5 * ureg.particle / ureg.mL,
        )
        instrument.fluidics.scatterer_collection.add_population(population)
    blocks = instrument.fluidics.generate_event_collection(
        run_time=50 * ureg.ms, sampling_rate=10 * ureg.MHz, random_state=42
    )
    arrivals = [block.get_quantity("Time").m_as("us") for block in blocks]
    row = []
    for width in windows:
        bins = np.arange(0, 50001, width)
        green, orange = [np.histogram(times, bins=bins)[0] for times in arrivals]
        occupied = green + orange > 0
        row.append(np.mean(((green > 0) & (orange > 0))[occupied]))
    fractions.append(row)

# %%
# The shaded intervals contain particles of both colors. No individual bead carries both
# labels.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

mixed = np.flatnonzero((green > 0) & (orange > 0))
start = max(0, bins[mixed[0]] - 80)
for row, times in enumerate(arrivals):
    left.vlines(
        times[(times >= start) & (times < start + 180)], row - 0.28, row + 0.28, color=colors[row]
    )
for i in mixed:
    if start <= bins[i] < start + 180:
        left.axvspan(bins[i], bins[i + 1], color=colors[2], alpha=0.16)
left.set(
    yticks=[0, 1],
    yticklabels=["Green", "Orange"],
    xlim=(start, start + 180),
    xlabel="Time (µs)",
    title="Mixed 6 µs bins at 80 million/mL",
)
for width, values in zip(windows, np.array(fractions).T):
    right.plot(rates, 100 * values, "o-", label=f"{width} µs")
right.set(
    title="Apparent dual positives",
    xlabel="Total concentration (million/mL)",
    ylabel="Mixed bins / occupied bins (%)",
)
right.legend(frameon=False)

plt.show()
