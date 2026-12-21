"""
Choose a timing tolerance from isolated beads
=============================================

Measure the delay from known arrivals to isolated maxima before matching a fresh
sample.

The shifted control counts any peak within tolerance after shifting by 37 µs,
ignoring window membership and uniqueness. It is a proximity diagnostic, not a false
discovery estimate.
"""

from FlowCyPy.plotting import panels
from FlowCyPy.plotting.distributions import histogram
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.digital_processing import DigitalProcessing, discriminator, peak_locator

# %%
# Start with the unfiltered detector signal
# -----------------------------------------

instrument = facs_canto(
    optical_power=200 * ureg.mW,
    background_power=0.1 * ureg.nW,
    include_rin_noise=False,
    include_shot_noise=True,
)

instrument.opto_electronics.analog_processing = []  # Bypass the preset analog filters.
collection = instrument.fluidics.scatterer_collection

beads = microbeads(
    name="Beads",
    diameter=100 * ureg.nm,
    refractive_index=1.39,
    concentration=2e7 * ureg.particle / ureg.mL,
)
collection.add_population(beads)

trigger = discriminator.FixedWindow(
    trigger_channel="forward",
    threshold=0.351 * ureg.nV,
    pre_buffer=5,
    post_buffer=60,
    max_triggers=-1,  # Record every trigger.
)

locator = peak_locator.GlobalPeakLocator(compute_width=False)

processing = DigitalProcessing(discriminator=trigger, peak_locator=locator)

# %%
# Estimate the delay using windows with exactly one arrival.

run = instrument.acquire(run_time=10 * ureg.ms, random_state=42)
processed = run.process(digital_processing=processing)
broad = processed.match_ground_truth(detector="forward", tolerance=2 * ureg.us)
occupancy = broad.events.groupby("TriggerID")["TriggerID"].transform("size")
isolated = broad.events[occupancy == 1]
errors = isolated.TimingError.dropna() * 1e6

# %%
# Use a fresh waveform to test the timing tolerance.

tolerances = np.arange(0.05, 1.51, 0.05)

test = instrument.acquire(run_time=10 * ureg.ms, random_state=65)
independent = test.process(digital_processing=processing)

peak_times = (
    independent.match_ground_truth(
        detector="forward", tolerance=2 * ureg.us
    ).peaks.TimeSeconds.to_numpy()
    * 1e6
)

arrival_times = independent.event_collection[0]["Time"].m_as("us")
shifted = (peak_times + 37) % 10000
nearest = np.min(abs(arrival_times[:, None] - shifted), axis=1)

# %%
# Choose a tolerance that accounts for electronics delay and limits accidental matches.

figure, (left, right) = panels(rows=1, columns=2)

left.add(histogram(values=errors, edges=np.histogram_bin_edges(errors, bins=20), showlegend=False))
left.axes(title="Isolated calibration matches", xlabel="Peak minus arrival (µs)", ylabel="Matches")
observed = [
    independent.match_ground_truth(detector="forward", tolerance=t * ureg.us).summary()["Recall"]
    for t in tolerances
]
right.series(tolerances, observed, name="One-to-one matches")
right.series(
    tolerances, [np.mean(nearest <= t) for t in tolerances], name="Shifted proximity", dash="dash"
)
right.axes(
    title="Independent test acquisition", xlabel="Allowed error (µs)", ylabel="Fraction of arrivals"
)

figure.show()
