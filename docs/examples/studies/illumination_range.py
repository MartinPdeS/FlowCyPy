"""
How much laser power is enough?
===============================

Sweep laser power with shot noise and laser intensity noise enabled. Reuse the same
arrival seed for both bead sizes.

Compare maxima within 2 µs of isolated arrivals against illustrative voltage limits.
The robust CV uses half the central 68% interval divided by the raw median.
"""

from FlowCyPy.plotting import panels
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads

powers = [10, 20, 50, 100, 150, 200, 300, 400]
limits = [0.4, 15]

# %%
# Identify a usable power range or show that the requirements conflict.

figure, (left, right) = panels(rows=1, columns=2)

for size in [75, 150]:
    fractions = []
    variation = []

    for power in powers:
        instrument = facs_canto(
            optical_power=power * ureg.mW,
            background_power=0.1 * ureg.nW,
            include_rin_noise=True,
            include_shot_noise=True,
        )

        instrument.opto_electronics.analog_processing = []  # Bypass the preset analog filters.

        beads = microbeads(
            name="Beads",
            diameter=size * ureg.nm,
            refractive_index=1.39,
            concentration=1e7 * ureg.particle / ureg.mL,
        )
        instrument.fluidics.scatterer_collection.add_population(beads)

        record = instrument.acquire(run_time=10 * ureg.ms, random_state=42)

        peaks = record.analog_peaks(
            detector="forward", half_window=2 * ureg.us, minimum_separation=8 * ureg.us
        )

        maxima = peaks["Height"].m_as("nV")
        fractions.append(100 * np.mean(maxima > limits[int(size == 150)]))
        variation.append(50 * np.diff(np.percentile(maxima, [16, 84]))[0] / np.median(maxima))

    left.axes(xscale="log")
    left.series(
        powers,
        fractions,
        mode="lines+markers",
        name="75 nm above threshold" if size == 75 else "150 nm above range",
        symbol="circle",
    )
    right.axes(xscale="log")
    right.series(powers, variation, mode="lines+markers", name=f"{size} nm", symbol="circle")

left.axes(title="Threshold 0.4 nV · ceiling 15 nV", ylabel="Isolated arrivals (%)", ylim=(-3, 110))
right.axes(title="Before clipping", ylabel="Robust CV (%)")

for axis in [left, right]:
    axis.axes(xlabel="Laser power (mW)")

figure.show()
