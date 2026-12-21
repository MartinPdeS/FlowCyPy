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

instrument = facs_canto(
    optical_power=200 * ureg.mW, background_power=0.1 * ureg.nW, include_rin_noise=False
)

instrument.opto_electronics.analog_processing = []  # Bypass the preset analog filters.

sizes = distributions.Normal(
    mean=70 * ureg.nm, standard_deviation=12 * ureg.nm, low_cutoff=30 * ureg.nm
)

beads = microbeads(
    name="Beads", diameter=sizes, refractive_index=1.39, concentration=3e7 * ureg.particle / ureg.mL
)
instrument.fluidics.scatterer_collection.add_population(beads)

run = instrument.acquire(run_time=30 * ureg.ms, random_state=14)
run.event_collection.convert_units({"Diameter": ureg.nm})
bins = np.arange(30, 116, 5)


# %%
# Quantify selection bias with the shift in median true diameter. Diameter comes from
# simulation truth.

figure, (left, right) = panels(rows=1, columns=2)

run.event_collection.plot(x="Diameter", bins=bins, panel=left, color="#d8e2eb")

for level in [0.32, 0.4, 0.6]:
    trigger = discriminator.FixedWindow(
        trigger_channel="forward",
        threshold=level * ureg.nV,
        pre_buffer=5,
        post_buffer=60,
        max_triggers=-1,  # Record every trigger.
    )

    global_locator = peak_locator.GlobalPeakLocator(compute_width=False)

    processing = DigitalProcessing(discriminator=trigger, peak_locator=global_locator)

    result = run.process(digital_processing=processing)

    truth = result.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
    efficiency = truth.efficiency(by="Diameter", bins=bins)
    observed = efficiency["Matched"]
    counts = observed.reindex(efficiency.index.categories, fill_value=0).to_numpy()
    left.series(bins, np.r_[counts, counts[-1]], name=f"{level} nV", width=2, shape="hv")
    reliable = efficiency.loc[efficiency["Arrivals"] >= 15]
    right.series(
        [interval.mid for interval in reliable.index],
        100 * reliable["Recall"],
        mode="lines+markers",
        name=f"{level} nV",
    )
    diameters = truth.events["Diameter"].m_as("nm")
    matched = diameters[truth.events["Matched"].to_numpy()]

    print(level, "nV · median shift (nm)", np.median(matched) - np.median(diameters))

left.axes(title="Same 900 arrivals", xlabel="True diameter (nm)", ylabel="Particles per 5 nm")
right.axes(
    title="Bins with at least 15 arrivals",
    xlabel="True diameter (nm)",
    ylabel="Matched (%)",
    ylim=(-3, 104),
)

figure.show()
