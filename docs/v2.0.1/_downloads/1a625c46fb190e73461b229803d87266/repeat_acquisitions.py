"""
Repeat an experiment with a random seed
=======================================

Run twice with the same seed, then repeat with different seeds. Keep the build and
worker count fixed.

The repeated run is checked peak by peak. Repeated seeds require
the same native build and worker count.
"""

from FlowCyPy.plotting import panels, COLORS as colors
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
digitizer.use_auto_range = False  # Keep the ADC scale fixed across runs.

for channel in ("forward", "side"):
    digitizer.set_channel_voltage_range(channel, -5 * ureg.nV, 15 * ureg.nV)

heights = []

for seed in [42, 42, *range(43, 54)]:
    result = instrument.run(run_time=3 * ureg.ms, random_state=seed)
    heights.append(result.peaks.xs("forward", level="Detector")["Height"].to_numpy())

np.testing.assert_array_equal(heights[0], heights[1])

# %%
# Separate repeatability of a run from variation between runs.

figure, (left, right) = panels(rows=1, columns=2)


# Plot each peak in acquisition order. The open circles show the replay.
window = np.arange(1, len(heights[0]) + 1)
left.series(
    window, heights[0], mode="lines+markers", name="Seed 42", color=colors[0], symbol="circle", width=1
)
left.series(
    window, heights[1], mode="markers", name="Replay", color=colors[1], symbol="circle-open", size=7.1
)
left.axes(
    title=f"All {len(window)} heights reproduced",
    xlabel="Window number",
    ylabel="Forward height (counts)",
)

for seed, values in enumerate(heights[1:], start=42):
    low, median, high = np.percentile(values, [10, 50, 90])

    for position in np.atleast_1d(seed):
        right.shape(
            type="line",
            x0=position,
            x1=position,
            y0=low,
            y1=high,
            line_color=colors[0],
            line_width=3,
            opacity=0.55,
        )

    right.series(seed, median, mode="markers", color=colors[1])

right.axes(
    title="Median and central 80% by run",
    xlabel="Random seed",
    ylabel="Forward height (counts)",
    xticks=range(42, 54, 2),
)

figure.show()
