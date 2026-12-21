"""
Test the J estimate across illumination powers
==============================================

Use one bead type, vary power and compare robust CV with inverse square root of the
median signal.

Each point summarizes one 5 ms run. Robust SD is half the 16th-to-84th percentile
interval. The fitted slope includes position variation and noise. A curved residual
pattern challenges the square-root approximation.
"""

from FlowCyPy.plotting import panels, COLORS as colors
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads

# %%
# Take isolated pulse maxima in voltage units to avoid ADC auto-ranging.
rows = []

for setting in [40, 60, 80, 100, 140, 180, 220]:
    for seed in range(3):
        instrument = facs_canto(
            optical_power=setting * ureg.mW,
            background_power=0.1 * ureg.nW,
            include_rin_noise=False,
            include_shot_noise=True,
        )

        instrument.opto_electronics.analog_processing = []  # Measure noise before analog filtering.

        beads = microbeads(
            name="Beads",
            diameter=100 * ureg.nm,
            refractive_index=1.39,
            concentration=2e7 * ureg.particle / ureg.mL,
        )
        instrument.fluidics.scatterer_collection.add_population(beads)

        run = instrument.acquire(run_time=5 * ureg.ms, random_state=seed)

        measured = run.analog_peaks(
            detector="forward", half_window=1 * ureg.us, minimum_separation=6 * ureg.us
        )

        baseline = np.median(run.signal.analog["forward"].m_as("nV"))

        peaks = measured["Height"].m_as("nV") - baseline
        low, median, high = np.percentile(peaks, [16, 50, 84])
        rows.append([median, (high - low) / 2, len(peaks)])

signal, spread, counts = np.array(rows).T

print("Isolated peaks per run", counts.min(), counts.max())
x, y = 1 / np.sqrt(signal), spread / signal
coefficient = (x @ y) / (x @ x)
prediction = coefficient * x

# %%
# Look for systematic deviations from zero rather than relying on a fitted slope alone.

figure, (left, right) = panels(rows=1, columns=2)

left.series(x, y, mode="markers", opacity=0.7)
left.series(x, prediction, color=colors[1])
left.axes(
    title=f"Through-origin fit · J = {coefficient:.3g} √nV",
    xlabel="Inverse square root of median (1/√nV)",
    ylabel="Robust CV",
)
right.series(signal, y - prediction, mode="markers", opacity=0.7)
right.reference(axis="y", start=0, color=colors[1], dash="dash")
right.axes(
    title="Check for systematic structure",
    xlabel="Median height (nV)",
    ylabel="Residual · Robust CV",
)

figure.show()
