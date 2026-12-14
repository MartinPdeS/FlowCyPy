"""
Test the J estimate across illumination powers
==============================================

Use one bead type, vary power and compare robust CV with inverse square root of the
median signal.

Each point summarizes one 5 ms run. Robust SD is half the 16th-to-84th percentile
interval. The fitted slope includes position variation and noise. A curved residual
pattern challenges the square-root approximation.
"""

import matplotlib.pyplot as plt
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


# %%
# Take isolated pulse maxima in voltage units to avoid ADC auto-ranging.
rows = []
for setting in [40, 60, 80, 100, 140, 180, 220]:
    for seed in range(3):
        run = acquire(density=2e7, seed=seed, power=setting)
        time = run.signal.analog["Time"].m_as("us")
        signal = run.signal.analog["forward"].m_as("nV")
        centers = np.sort(run.event_collection[0]["Time"].m_as("us"))
        isolated = centers[(np.diff(centers, prepend=0) > 6) & (np.diff(centers, append=5000) > 6)]
        peaks = np.array([signal[abs(time - center) < 1].max() for center in isolated]) - np.median(
            signal
        )
        low, median, high = np.percentile(peaks, [16, 50, 84])
        rows.append([median, (high - low) / 2, len(peaks)])
signal, spread, counts = np.array(rows).T
print("Isolated peaks per run", counts.min(), counts.max())
x, y = 1 / np.sqrt(signal), spread / signal
coefficient = (x @ y) / (x @ x)
prediction = coefficient * x

# %%
# Look for systematic deviations from zero rather than relying on a fitted slope alone.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

left.scatter(x, y, alpha=0.7)
left.plot(x, prediction, color=colors[1])
left.set(
    title=f"Through-origin fit · J = {coefficient:.3g} √nV",
    xlabel="Inverse square root of median (1/√nV)",
    ylabel="Robust CV",
)
right.scatter(signal, y - prediction, alpha=0.7)
right.axhline(0, ls="--", color=colors[1])
right.set(
    title="Check for systematic structure", xlabel="Median height (nV)", ylabel="Residual · Robust CV"
)

plt.show()
