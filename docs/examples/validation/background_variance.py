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


def acquire(
    *, diameter=100, index=1.39, density=1e7, duration=5, seed=42, power=200, background=0.1, noise=True
):
    """Simulate a raw waveform for identical spheres.

    Parameters
    ----------
    diameter, index, density : float
        Diameter in nm, particle index and concentration in particles/mL.
    duration, seed : int
        Duration in ms and random seed.
    power, background : float
        Laser power in mW and background in nW.
    noise : bool
        Include shot noise.

    Returns
    -------
    RunRecord
        Unfiltered acquisition with the laser intensity noise disabled.
    """
    instrument = facs_canto(
        optical_power=power * ureg.mW,
        background_power=background * ureg.nW,
        include_rin_noise=False,
        include_shot_noise=noise,
    )
    instrument.opto_electronics.analog_processing = []
    sample = microbeads(
        name="Beads",
        diameter=diameter * ureg.nm,
        refractive_index=index,
        concentration=density * ureg.particle / ureg.mL,
    )
    instrument.fluidics.scatterer_collection.add_population(sample)
    return instrument.acquire(run_time=duration * ureg.ms, random_state=seed)


levels = np.geomspace(0.05, 5, 8)
rows = []
for power in levels:
    for seed in range(3):
        blank = acquire(density=0, background=power, seed=seed)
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
