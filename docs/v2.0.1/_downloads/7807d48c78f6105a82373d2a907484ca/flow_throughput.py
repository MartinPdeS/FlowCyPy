"""
How does sample flow affect throughput and precision?
=====================================================

Sweep sample flow at fixed sheath flow and concentration. Compare the recorded
window rate and the variation in forward peak heights.

Use half the central 68% interval divided by the median of recorded heights. This
statistic includes coincidence and threshold selection.
"""

from FlowCyPy.plotting import panels
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.digital_processing import DigitalProcessing, discriminator, peak_locator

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

    instrument.opto_electronics.analog_processing = []  # Bypass the preset analog filters.

    sample = microbeads(
        name="Beads",
        diameter=100 * ureg.nm,
        refractive_index=1.39,
        concentration=3e7 * ureg.particle / ureg.mL,
    )
    instrument.fluidics.scatterer_collection.add_population(sample)

    acquisition = instrument.acquire(run_time=20 * ureg.ms, random_state=42)

    trigger = discriminator.FixedWindow(
        trigger_channel="forward",
        threshold=0.4 * ureg.nV,
        pre_buffer=5,
        post_buffer=60,
        max_triggers=-1,  # Record every trigger.
    )

    global_locator = peak_locator.GlobalPeakLocator(compute_width=False)

    processing = DigitalProcessing(discriminator=trigger, peak_locator=global_locator)

    result = acquisition.process(digital_processing=processing)
    heights = result.peaks.xs("forward", level="Detector").Height
    rates.append(len(heights) / 20)
    spreads.append(50 * np.diff(np.percentile(heights, [16, 84]))[0] / np.median(heights))

# %%
# Compare the window rate with the known sample flux. Multiple particles can share one
# window.

figure, (left, right) = panels(rows=1, columns=2)

left.series(flows, np.array(flows) * 0.5, name="Expected arrivals", dash="dash")
left.series(flows, rates, mode="lines+markers", name="Recorded windows", symbol="circle")
left.axes(title="20 ms exposure", ylabel="Rate (thousands/s)")
right.series(flows, spreads, mode="lines+markers", symbol="circle")
right.axes(title="Forward peak variability", ylabel="Robust CV of ADC counts (%)")

for axis in [left, right]:
    axis.axes(xlabel="Sample flow (µL/min)")

figure.show()
