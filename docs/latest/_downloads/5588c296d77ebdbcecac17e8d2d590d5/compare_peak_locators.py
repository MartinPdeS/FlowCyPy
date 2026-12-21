"""
Compare peak locators on identical samples
==========================================

Run two locators on identical digital segments. Compare each forward candidate
with the maximum of its window.

Local maxima are candidates, not particle counts. The same peak can appear in
overlapping subwindows.
"""

from FlowCyPy.plotting import panels, COLORS as colors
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

original = record.peaks.xs("forward", level="Detector")
candidates = segmented.peaks.xs("forward", level="Detector")
candidates = candidates.loc[candidates.Index >= 0]
highest = candidates.groupby(level="SegmentID").first()
reference = original.droplevel("PeakID").loc[highest.index]

# %%
# Separate disagreements about the number of peaks from differences in amplitude.

figure, (left, right) = panels(rows=1, columns=2)

aligned = reference.reindex(candidates.index.get_level_values("SegmentID"))
offset = candidates.Index.to_numpy() - aligned.Index.to_numpy()
relative = candidates.Height.to_numpy() / aligned.Height.to_numpy()
other = offset != 0
left.add(
    histogram(
        values=offset[other],
        edges=np.histogram_bin_edges(offset[other], bins=np.arange(-65, 67, 3)),
        marker_color=colors[0],
        showlegend=False,
    )
)
left.axes(
    title="Candidates away from the maximum",
    xlabel="Offset from global peak (samples)",
    ylabel="Candidates",
)
right.series(offset[other], relative[other], mode="markers", size=4.7, opacity=0.4)
right.axes(
    title="Strength of secondary candidates",
    xlabel="Offset from global peak (samples)",
    ylabel="Height / global peak height",
)

print("Candidates at the global maximum", sum(~other), "of", len(offset))
figure.show()
