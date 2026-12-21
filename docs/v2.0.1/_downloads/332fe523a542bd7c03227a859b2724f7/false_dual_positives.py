"""
Can dual positivity arise from coincident single-positive particles?
====================================================================

Count time bins containing both colors in a simulated stream of single-positive
beads.

Green and orange denote mutually exclusive particle identities. Assume perfect color
detection and fixed time bins. This isolates coincidence before spillover, waveform
processing or threshold losses.
"""

from FlowCyPy.plotting import panels, COLORS as colors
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

figure, (left, right) = panels(rows=1, columns=2)

mixed = np.flatnonzero((green > 0) & (orange > 0))
start = max(0, bins[mixed[0]] - 80)

for row, times in enumerate(arrivals):
    for position in np.atleast_1d(times[(times >= start) & (times < start + 180)]):
        left.shape(
            type="line", x0=position, x1=position, y0=row - 0.28, y1=row + 0.28, line_color=colors[row]
        )

for i in mixed:
    if start <= bins[i] < start + 180:
        left.reference(axis="x", start=bins[i], stop=bins[i + 1], color=colors[2], opacity=0.16)

left.axes(
    yticks=[0, 1],
    yticklabels=["Green", "Orange"],
    xlim=(start, start + 180),
    xlabel="Time (µs)",
    title="Mixed 6 µs bins at 80 million/mL",
)

for width, values in zip(windows, np.array(fractions).T):
    right.series(rates, 100 * values, mode="lines+markers", name=f"{width} µs", symbol="circle")

right.axes(
    title="Apparent dual positives",
    xlabel="Total concentration (million/mL)",
    ylabel="Mixed bins / occupied bins (%)",
)

figure.show()
