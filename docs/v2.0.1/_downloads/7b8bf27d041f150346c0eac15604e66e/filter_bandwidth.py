"""
Choose a low-pass bandwidth
===========================

Replay identical noisy pulses at several filter cutoffs. Account for delay when
comparing peak locations.

Use the same waveform throughout. Estimate noise at least 5 µs from arrivals and use
peaks separated from their neighbors by more than 10 µs.
"""

from FlowCyPy.plotting import panels, COLORS as colors
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.opto_electronics import circuits

instrument = facs_canto(
    optical_power=200 * ureg.mW,
    background_power=0.1 * ureg.nW,
    include_rin_noise=False,
    include_shot_noise=True,
)

instrument.opto_electronics.analog_processing = []  # Apply the test filter separately.

beads = microbeads(
    name="Beads",
    diameter=100 * ureg.nm,
    refractive_index=1.39,
    concentration=1e7 * ureg.particle / ureg.mL,
)
instrument.fluidics.scatterer_collection.add_population(beads)

run = instrument.acquire(run_time=5 * ureg.ms, random_state=42)
signal = run.signal.analog
time = signal["Time"].m_as("us")
raw = signal["forward"]
arrivals = np.sort(run.event_collection[0]["Time"].m_as("us"))
quiet = np.ones(len(time), bool)

for center in arrivals:
    quiet[abs(time - center) < 5] = False

cutoffs = [0.25, 0.5, 1, 1.5, 2, 3, 4]
rows = []

for cutoff in cutoffs:
    circuit = circuits.BesselLowPass(cutoff_frequency=cutoff * ureg.MHz, order=4, gain=1)

    filtered = circuit.process(
        signal=raw.copy(), sampling_rate=instrument.opto_electronics.digitizer.sampling_rate
    )

    peaks = run.analog_peaks(
        detector="forward",
        half_window=4 * ureg.us,
        minimum_separation=10 * ureg.us,
        waveform=filtered,
    )

    baseline = filtered.m_as("nV")[quiet]
    rows.append(
        [
            np.std(baseline),
            np.median(peaks["Height"].m_as("nV")) - np.median(baseline),
            np.median(peaks["Delay"].m_as("us")),
        ]
    )

noise, height, delay = np.array(rows).T

# %%
# Identify settings that suppress noise without excessive amplitude loss.

figure, (left, right) = panels(rows=1, columns=2)

left.series(noise, height, mode="lines+markers", symbol="circle")

for x, y, cutoff in zip(noise, height, cutoffs, strict=True):
    if cutoff in [cutoffs[0], cutoffs[2], cutoffs[-1]]:
        left.note(x=x, y=y, text=str(cutoff), yshift=9)

left.axes(
    title="Cutoff labels in MHz",
    xlabel="Baseline SD (nV)",
    ylabel="Median height above baseline (nV)",
)
right.series(cutoffs, delay, mode="lines+markers", color=colors[1], symbol="square")
right.axes(
    title=f"{len(peaks)} isolated arrivals",
    xlabel="Cutoff (MHz)",
    ylabel="Median peak delay (µs)",
)

figure.show()
