"""
Does the trigger change the apparent size distribution?
=======================================================

Generate one broad size distribution. Reprocess the same waveform at three
thresholds.

Match the same input particles at each threshold. The diameter labels come from the
simulated arrivals. The right panel omits sparse bins.
"""

from FlowCyPy.plotting import panels
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.fluidics import distributions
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


instrument = facs_canto(
    optical_power=200 * ureg.mW, background_power=0.1 * ureg.nW, include_rin_noise=False
)
instrument.opto_electronics.analog_processing = []
sizes = distributions.Normal(mean=70 * ureg.nm, standard_deviation=12 * ureg.nm, low_cutoff=30 * ureg.nm)
beads = microbeads(
    name="Beads", diameter=sizes, refractive_index=1.39, concentration=3e7 * ureg.particle / ureg.mL
)
instrument.fluidics.scatterer_collection.add_population(beads)
run = instrument.acquire(run_time=30 * ureg.ms, random_state=14)
diameters = run.event_collection[0]["Diameter"].m_as("nm")
bins = np.arange(30, 116, 5)
total, _ = np.histogram(diameters, bins)

# %%
# Quantify selection bias with the shift in median true diameter. Diameter comes from
# simulation truth.

figure, (left, right) = panels(rows=1, columns=2)

left.series(bins, np.r_[total, total[-1]], name="Input", color="#d8e2eb", shape="hv")
for level in [0.32, 0.4, 0.6]:
    result = process(acquisition=run, threshold=level)
    matches = result.match_ground_truth(
        detector="forward", tolerance=0.5 * ureg.us
    ).events.Matched.to_numpy()
    observed, _ = np.histogram(diameters[matches], bins)
    left.series(bins, np.r_[observed, observed[-1]], name=f"{level} nV", width=2, shape="hv")
    good = total >= 15
    right.series(
        (bins[:-1] + 2.5)[good],
        100 * observed[good] / total[good],
        mode="lines+markers",
        name=f"{level} nV",
        symbol="circle",
    )
    print(level, "nV · median shift (nm)", np.median(diameters[matches]) - np.median(diameters))
left.axes(title="Same 900 arrivals", xlabel="True diameter (nm)", ylabel="Particles per 5 nm")
right.axes(
    title="Bins with at least 15 arrivals",
    xlabel="True diameter (nm)",
    ylabel="Matched (%)",
    ylim=(-3, 104),
)

figure.show()
