"""
Choose a low-pass bandwidth
===========================

Replay identical noisy pulses at several filter cutoffs. Account for delay when
comparing peak locations.

Use the same waveform throughout. Estimate noise at least 5 µs from arrivals and use
peaks separated from their neighbors by more than 10 µs.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.opto_electronics import circuits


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


run = acquire(density=1e7, duration=5)
signal = run.signal.analog
time = signal["Time"].m_as("us")
raw = signal["forward"]
arrivals = np.sort(run.event_collection[0]["Time"].m_as("us"))
quiet = np.ones(len(time), bool)
for center in arrivals:
    quiet[abs(time - center) < 5] = False
separated = arrivals[(np.diff(arrivals, prepend=0) > 10) & (np.diff(arrivals, append=5000) > 10)]
cutoffs = [0.25, 0.5, 1, 1.5, 2, 3, 4]
rows = []
for cutoff in cutoffs:
    circuit = circuits.BesselLowPass(cutoff_frequency=cutoff * ureg.MHz, order=4, gain=1)
    values = circuit.process(signal=raw.copy(), sampling_rate=10 * ureg.MHz).m_as("nV")
    maxima = [np.argmax(values[abs(time - center) < 4]) for center in separated]
    indices = [
        np.flatnonzero(abs(time - center) < 4)[position]
        for center, position in zip(separated, maxima, strict=True)
    ]
    rows.append(
        [
            np.std(values[quiet]),
            np.median(values[indices]) - np.median(values[quiet]),
            np.median(time[indices] - separated),
        ]
    )
noise, height, delay = np.array(rows).T

# %%
# Identify settings that suppress noise without excessive amplitude loss.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

left.plot(noise, height, "o-")
for x, y, cutoff in zip(noise, height, cutoffs, strict=True):
    if cutoff in [cutoffs[0], cutoffs[2], cutoffs[-1]]:
        left.annotate(str(cutoff), (x, y), xytext=(0, 7), textcoords="offset points")
left.margins(0.18)
left.set(
    title="Cutoff labels in MHz", xlabel="Baseline SD (nV)", ylabel="Median height above baseline (nV)"
)
right.plot(cutoffs, delay, "s-", color=colors[1])
right.set(
    title=f"{len(separated)} isolated arrivals", xlabel="Cutoff (MHz)", ylabel="Median peak delay (µs)"
)

plt.show()
