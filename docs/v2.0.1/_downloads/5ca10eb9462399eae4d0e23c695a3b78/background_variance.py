"""
Check shot-noise scaling
========================

Use replicate uniform backgrounds at several powers. Keep bandwidth and gains fixed
and isolate the modeled shot-noise contribution.

Use three 5 ms blanks at each laser-independent background level with no intensity
noise and no analog filtering. The intercept is fitted, not constrained.
"""

from FlowCyPy.plotting import panels, COLORS as colors
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads

levels = np.geomspace(0.05, 5, 8)
rows = []

for power in levels:
    for seed in range(3):
        instrument = facs_canto(
            optical_power=200 * ureg.mW,
            background_power=power * ureg.nW,
            include_rin_noise=False,
            include_shot_noise=True,
        )

        instrument.opto_electronics.analog_processing = []  # Measure noise before analog filtering.

        beads = microbeads(
            name="Beads",
            diameter=100 * ureg.nm,
            refractive_index=1.39,
            concentration=0 * ureg.particle / ureg.mL,
        )
        instrument.fluidics.scatterer_collection.add_population(beads)

        blank = instrument.acquire(run_time=5 * ureg.ms, random_state=seed)
        values = blank.signal.analog["forward"].m_as("nV")
        rows.append((values.mean(), values.var(ddof=1)))

mean, variance = np.array(rows).T
slope, intercept = np.polyfit(mean, variance, 1)
prediction = slope * mean + intercept

print("Variance slope (nV)", slope, "Intercept (nV²)", intercept)

# %%
# Separate the intercept from the signal-dependent term.

figure, (left, right) = panels(rows=1, columns=2)

left.series(mean, variance, mode="markers")
left.series(mean, prediction, color=colors[1], dash="dash")
left.axes(title="Shot noise on a steady background", ylabel="Variance (nV²)")
right.series(mean, variance - prediction, mode="markers")
right.reference(axis="y", start=0, color=colors[1], dash="dash")
right.axes(title="Residual from a linear fit", ylabel="Variance residual (nV²)")

for panel in (left, right):
    panel.axes(xlabel="Mean signal (nV)")

figure.show()
