"""
Measure peak height, area and width
===================================

Run a locator with area and width enabled. Check the baseline and support convention
before comparing metrics.

The default support spans the complete segment, so the width reflects the window
length. The height is a maximum, and area includes the baseline. Counts are sampled
every 0.1 µs.
"""

from FlowCyPy.plotting import panels, COLORS as colors
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.fluidics import distributions
from FlowCyPy.digital_processing import DigitalProcessing, discriminator, peak_locator

instrument = facs_canto(
    optical_power=200 * ureg.mW,
    background_power=0.1 * ureg.nW,
    include_rin_noise=False,
    include_shot_noise=True,
)

instrument.opto_electronics.analog_processing = []  # Bypass the preset analog filters.

beads = microbeads(
    name="Beads",
    diameter=distributions.Normal(
        mean=100 * ureg.nm,
        standard_deviation=0.045 * 100 * ureg.nm,
        low_cutoff=0.8 * 100 * ureg.nm,
    ),
    refractive_index=1.39,
    concentration=2e7 * ureg.particle / ureg.mL,
)
instrument.fluidics.scatterer_collection.add_population(beads)

acquisition = instrument.acquire(run_time=30 * ureg.ms, random_state=42)

trigger = discriminator.FixedWindow(
    trigger_channel="forward",
    threshold=0.351 * ureg.nV,
    pre_buffer=5,
    post_buffer=60,
    max_triggers=-1,  # Record every trigger.
)

global_locator = peak_locator.GlobalPeakLocator(compute_width=False)

processing = DigitalProcessing(discriminator=trigger, peak_locator=global_locator)

record = acquisition.process(digital_processing=processing)
locator = peak_locator.GlobalPeakLocator(compute_area=True, compute_width=True)
measured = record.locate_peaks(peak_locator=locator)

peaks = measured.peaks.xs("forward", level="Detector")
window = measured.signal.digital.loc[peaks.index[0][0]]
codes = window["forward"].to_numpy()
times = np.arange(len(codes)) / 10

# %%
# Convert sample widths to time using the acquisition sampling rate.

figure, (left, right) = panels(rows=1, columns=2)

left.band(times, 0, codes, opacity=0.2, name="Full window")
left.series(
    times,
    codes,
)
left.series(times[codes.argmax()], codes.max(), mode="markers", name="Maximum", color=colors[1])
left.axes(
    title="Digital samples", xlabel="Time from window start (µs)", ylabel="Forward signal (counts)"
)

truth = measured.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)

labels = (
    truth.peaks["WindowArrivals"]
    .gt(1)
    .map({True: "Multiple arrivals", False: "At most one arrival"})
)
measured.plot_peaks(
    x="forward",
    y=("forward", "Area"),
    labels=labels,
    panel=right,
    title=f"Median support · {peaks.Width.median() / 10:.2f} µs",
    ylabel="Area (count samples)",
)

figure.show()
