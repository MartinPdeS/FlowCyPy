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
    truth.peaks["WindowArrivals"].gt(1).map({True: "Multiple arrivals", False: "At most one arrival"})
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
