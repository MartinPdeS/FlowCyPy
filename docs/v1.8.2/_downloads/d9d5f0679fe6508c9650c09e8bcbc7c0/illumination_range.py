"""
How much laser power is enough?
===============================

Sweep laser power with shot noise and laser intensity noise enabled. Reuse the same
arrival seed for both bead sizes.

Compare maxima within 2 µs of isolated arrivals against illustrative voltage limits.
The robust CV uses half the central 68% interval divided by the raw median.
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
        Unfiltered acquisition with the laser intensity noise enabled.
    """
    instrument = facs_canto(
        optical_power=power * ureg.mW,
        background_power=background * ureg.nW,
        include_rin_noise=True,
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


powers = [10, 20, 50, 100, 150, 200, 300, 400]
limits = [0.4, 15]

# %%
# Identify a usable power range or show that the requirements conflict.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

for size in [75, 150]:
    fractions = []
    variation = []
    for power in powers:
        record = acquire(diameter=size, power=power, duration=10)
        time = record.signal.analog["Time"].m_as("us")
        signal = record.signal.analog["forward"].m_as("nV")
        arrivals = np.sort(record.event_collection[0].get_quantity("Time").m_as("us"))
        gaps = np.diff(np.r_[0, arrivals, 10000])
        isolated = arrivals[np.minimum(gaps[1:], gaps[:-1]) > 8]
        maxima = np.array([signal[i - 20 : i + 21].max() for i in np.searchsorted(time, isolated)])
        fractions.append(100 * np.mean(maxima > limits[int(size == 150)]))
        variation.append(50 * np.diff(np.percentile(maxima, [16, 84]))[0] / np.median(maxima))
    left.semilogx(
        powers, fractions, "o-", label="75 nm above threshold" if size == 75 else "150 nm above range"
    )
    right.semilogx(powers, variation, "o-", label=f"{size} nm")
left.set(title="Threshold 0.4 nV · ceiling 15 nV", ylabel="Isolated arrivals (%)", ylim=(-3, 110))
right.set(title="Before clipping", ylabel="Robust CV (%)")
for axis in [left, right]:
    axis.set_xlabel("Laser power (mW)")
    axis.legend(frameon=False, fontsize=8)

plt.show()
