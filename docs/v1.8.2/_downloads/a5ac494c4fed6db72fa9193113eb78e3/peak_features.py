"""
Measure peak height, area and width
===================================

Run a locator with area and width enabled. Check the baseline and support convention
before comparing metrics.

The default support spans the complete segment, so the width reflects the window
length. The height is a maximum, and area includes the baseline. Counts are sampled
every 0.1 µs.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.fluidics import distributions
from FlowCyPy.digital_processing import DigitalProcessing, discriminator, peak_locator


def acquire(
    *, diameter=100, index=1.39, density=1e7, duration=5, seed=42, power=200, background=0.1, noise=True
):
    """Simulate a raw waveform for spheres with a 4.5% diameter CV.

    Parameters
    ----------
    diameter, index, density : float
        Mean diameter in nm, particle index and concentration in particles/mL.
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
        diameter=distributions.Normal(
            mean=diameter * ureg.nm,
            standard_deviation=0.045 * diameter * ureg.nm,
            low_cutoff=0.8 * diameter * ureg.nm,
        ),
        refractive_index=index,
        concentration=density * ureg.particle / ureg.mL,
    )
    instrument.fluidics.scatterer_collection.add_population(sample)
    return instrument.acquire(run_time=duration * ureg.ms, random_state=seed)


def process(*, acquisition, threshold=0.351, post=60):
    """Trigger on forward voltage and report one maximum per channel.

    Parameters
    ----------
    acquisition : RunRecord
        Raw signal sampled at 10 MHz.
    threshold, post : float, int
        Absolute threshold in nV and samples after crossing.

    Returns
    -------
    RunRecord
        Processed acquisition including digital segments.
    """
    trigger = discriminator.FixedWindow(
        trigger_channel="forward",
        threshold=threshold * ureg.nV,
        pre_buffer=5,
        post_buffer=post,
        max_triggers=-1,
    )
    locator = peak_locator.GlobalPeakLocator(compute_width=False)
    processing = DigitalProcessing(discriminator=trigger, peak_locator=locator)
    return acquisition.process(digital_processing=processing)


record = process(acquisition=acquire(diameter=100, density=2e7, duration=30))
locator = peak_locator.GlobalPeakLocator(compute_area=True, compute_width=True)
measured = record.locate_peaks(peak_locator=locator)
peaks = measured.peaks.xs("forward", level="Detector")
window = measured.signal.digital.loc[peaks.index[0][0]]
codes = window["forward"].to_numpy()
times = np.arange(len(codes)) / 10

# %%
# Convert sample widths to time using the acquisition sampling rate.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

left.fill_between(times, codes, alpha=0.2, label="Full window")
left.plot(times, codes)
left.scatter(times[codes.argmax()], codes.max(), c=colors[1], zorder=4, label="Maximum")
left.set(title="Digital samples", xlabel="Time from window start (µs)", ylabel="Forward signal (counts)")
left.legend(frameon=False)
truth = measured.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
occupancy = truth.events.TriggerID.value_counts()
multiple = peaks.index.get_level_values("SegmentID").isin(occupancy[occupancy > 1].index)
for mask, label in [(~multiple, "At most one arrival"), (multiple, "Multiple arrivals")]:
    right.scatter(peaks.Height[mask], peaks.Area[mask], s=13, alpha=0.55, edgecolors="none", label=label)
right.legend(frameon=False, fontsize=8)
right.set(
    title=f"Median support · {peaks.Width.median() / 10:.2f} µs",
    xlabel="Height (counts)",
    ylabel="Area (count samples)",
)

plt.show()
