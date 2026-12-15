"""
How does sample flow affect throughput and precision?
=====================================================

Sweep sample flow at fixed sheath flow and concentration. Compare the recorded
window rate and the variation in forward peak heights.

Use half the central 68% interval divided by the median of recorded heights. This
statistic includes coincidence and threshold selection.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.digital_processing import DigitalProcessing, discriminator, peak_locator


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


flows = [5, 10, 20, 40, 60, 80, 120]
rates = []
spreads = []
for flow in flows:
    instrument = facs_canto(
        sample_volume_flow=flow * ureg.uL / ureg.minute,
        optical_power=200 * ureg.mW,
        background_power=0.1 * ureg.nW,
        include_rin_noise=False,
    )
    instrument.opto_electronics.analog_processing = []
    sample = microbeads(
        name="Beads",
        diameter=100 * ureg.nm,
        refractive_index=1.39,
        concentration=3e7 * ureg.particle / ureg.mL,
    )
    instrument.fluidics.scatterer_collection.add_population(sample)
    acquisition = instrument.acquire(run_time=20 * ureg.ms, random_state=42)
    result = process(acquisition=acquisition, threshold=0.4)
    heights = result.peaks.xs("forward", level="Detector").Height
    rates.append(len(heights) / 20)
    spreads.append(50 * np.diff(np.percentile(heights, [16, 84]))[0] / np.median(heights))

# %%
# Compare the window rate with the known sample flux. Multiple particles can share one
# window.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

left.plot(flows, np.array(flows) * 0.5, "--", label="Expected arrivals")
left.plot(flows, rates, "o-", label="Recorded windows")
left.legend(frameon=False)
left.set(title="20 ms exposure", ylabel="Rate (thousands/s)")
right.plot(flows, spreads, "o-")
right.set(title="Forward peak variability", ylabel="Robust CV of ADC counts (%)")
for axis in [left, right]:
    axis.set_xlabel("Sample flow (µL/min)")

plt.show()
