"""
Do not pair unrelated peaks across channels
===========================================

Check whether peaks with the same height rank occur at the same time in both channels.

The labels are ranks in descending height. Overlapping subwindows can duplicate
maxima. Check time consistency before pairing channel features.
"""

from FlowCyPy.plotting import panels
from FlowCyPy.plotting.distributions import histogram
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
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
    diameter=95 * ureg.nm,
    refractive_index=1.39,
    concentration=1e8 * ureg.particle / ureg.mL,
)
instrument.fluidics.scatterer_collection.add_population(beads)

acquisition = instrument.acquire(run_time=5 * ureg.ms, random_state=42)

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

locator = peak_locator.SlidingWindowPeakLocator(
    window_size=24, window_step=20, max_number_of_peaks=3
)

segmented = record.locate_peaks(peak_locator=locator)

indices = segmented.peaks["Index"].unstack("Detector")
valid = indices.loc[(indices >= 0).all(axis=1)]
offset = (valid.forward - valid.side).abs()
segment = offset.idxmax()[0]

digital = segmented.signal.digital.loc[segment]

# %%
# Compare the time difference with the sampling interval and any known detector delay.
# Large discrepancies need inspection.

figure, (left, right) = panels(rows=1, columns=2)

for name in ["forward", "side"]:
    values = digital[name].to_numpy()
    left.series(np.arange(len(values / values.max())), values / values.max(), name=name)

    for rank, position in valid.loc[segment, name].items():
        left.note(x=position, y=values[int(position)] / values.max(), text=str(rank + 1))

left.axes(title=f"Height ranks · window {segment}", xlabel="Sample index", ylabel="Relative height")
right.add(
    histogram(
        values=offset / 10, edges=np.histogram_bin_edges(offset / 10, bins=20), showlegend=False
    )
)
right.axes(
    title="Same rank across channels",
    xlabel="Absolute timing difference (µs)",
    ylabel="Paired candidates",
    yscale="log",
)

figure.show()
