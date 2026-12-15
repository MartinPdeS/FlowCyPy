"""
Compare peak locators on identical samples
==========================================

Run two locators on identical digital segments. Compare each forward candidate
with the maximum of its window.

Local maxima are candidates, not particle counts. The same peak can appear in
overlapping subwindows.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.digital_processing import DigitalProcessing, discriminator, peak_locator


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


acquisition = acquire(diameter=95, density=1e8)
record = process(acquisition=acquisition)
locator = peak_locator.SlidingWindowPeakLocator(window_size=24, window_step=20, max_number_of_peaks=3)
segmented = record.locate_peaks(peak_locator=locator)

original = record.peaks.xs("forward", level="Detector")
candidates = segmented.peaks.xs("forward", level="Detector")
candidates = candidates.loc[candidates.Index >= 0]
highest = candidates.groupby(level="SegmentID").first()
reference = original.droplevel("PeakID").loc[highest.index]

# %%
# Separate disagreements about the number of peaks from differences in amplitude.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)


aligned = reference.reindex(candidates.index.get_level_values("SegmentID"))
offset = candidates.Index.to_numpy() - aligned.Index.to_numpy()
relative = candidates.Height.to_numpy() / aligned.Height.to_numpy()
other = offset != 0
left.hist(offset[other], bins=np.arange(-65, 67, 3), color=colors[0])
left.set(
    title="Candidates away from the maximum",
    xlabel="Offset from global peak (samples)",
    ylabel="Candidates",
)
right.scatter(offset[other], relative[other], s=12, alpha=0.4)
right.set(
    title="Strength of secondary candidates",
    xlabel="Offset from global peak (samples)",
    ylabel="Height / global peak height",
)
print("Candidates at the global maximum", sum(~other), "of", len(offset))
plt.show()
