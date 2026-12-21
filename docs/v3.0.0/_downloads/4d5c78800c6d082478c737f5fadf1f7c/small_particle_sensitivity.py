"""
Why can a cytometer see cells but miss 130 nm particles?
========================================================

Keep the 488 nm laser at 100 mW. Open the side-scatter aperture, then compare
two backgrounds at the same aperture. Can a 5 µm sphere still give a convincing
signal when most 130 nm particles go missing?

Modify the FACSCanto preset to compare hypothetical designs. The background
power per channel is an input, independent of numerical aperture (NA). The
clean design assumes better stray-light rejection without losing particle
signal. The spheres have refractive index 1.39. They are optical controls,
not a model of a particular cell type or commercial instrument.
"""

import numpy as np
from FlowCyPy.detectors.photomultipliers import pmt
from FlowCyPy.digital_processing import DigitalProcessing, discriminator, peak_locator
from FlowCyPy.fluidics import distributions
from FlowCyPy.electronics import circuits
from FlowCyPy.plotting import panels
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.units import ureg

# %%
# **Calibrate each design on a blank.** FlowCyPy simulates shot noise and
# filters both channels with a 2 MHz low-pass filter. Use the same percentile
# of the filtered SSC voltage in every design. Check a fresh 20 ms blank
# because identical percentiles need not give identical trigger rates.
#
# The third column is the assumed background power in nW per detector.

designs = [
    ("Cell setup", 0.55, 0.1),
    ("Open aperture", 0.80, 0.22),
    ("Stray light", 0.80, 3.0),
    ("Clean optics", 0.80, 0.022),
]

sizes = [90, 110, 130, 150, 170, 190, 210, 230]
results = {}

for name, aperture, background in designs:
    instrument = facs_canto(
        optical_power=100 * ureg.mW,
        background_power=background * ureg.nW,
        include_shot_noise=True,
        include_rin_noise=False,
    )

    forward = pmt(
        name="FSC",
        phi_angle=0 * ureg.degree,
        numerical_aperture=0.2,
        cache_numerical_aperture=0.05,
        dark_current=0 * ureg.pA,
        sampling=200,
    )

    side = pmt(
        name="SSC",
        phi_angle=90 * ureg.degree,
        numerical_aperture=aperture,
        dark_current=0 * ureg.pA,
        sampling=200,
    )

    optics = instrument.optics
    electronics = instrument.electronics
    optics.detectors = [forward, side]

    electronics.analog_processing = [
        circuits.BesselLowPass(cutoff_frequency=2 * ureg.MHz, order=4, gain=1)
    ]

    blank = microbeads(
        name="Blank",
        diameter=130 * ureg.nm,
        refractive_index=1.39,
        concentration=0 * ureg.particle / ureg.mL,
    )

    collection = instrument.fluidics.scatterer_collection
    collection.add_population(blank)

    calibration = instrument.run(
        run_time=10 * ureg.ms, random_state=11, digital_processing=DigitalProcessing()
    )

    threshold = np.quantile(calibration.signal.analog["SSC"].m_as("nV"), 0.99995) * ureg.nV

    trigger = discriminator.FixedWindow(
        trigger_channel="SSC", threshold=threshold, pre_buffer=10, post_buffer=65, max_triggers=-1
    )

    locator = peak_locator.GlobalPeakLocator(compute_width=False)
    instrument.digital_processing = DigitalProcessing(discriminator=trigger, peak_locator=locator)

    validation_blank = instrument.run(run_time=20 * ureg.ms, random_state=12)

    large = microbeads(
        name="5 µm",
        diameter=5 * ureg.um,
        refractive_index=1.39,
        concentration=1e7 * ureg.particle / ureg.mL,
    )

    collection.populations = [large]

    control = instrument.run(run_time=5 * ureg.ms, random_state=21)
    large_truth = control.match_ground_truth(detector="SSC", tolerance=0.8 * ureg.us)

    # Auto-range the bright control separately. Use the same fixed ADC ranges
    # for the small-particle runs so the two scatter plots are comparable.

    electronics.digitizer.use_auto_range = False  # Keep the ADC scale fixed across runs.
    electronics.digitizer.set_channel_voltage_range("SSC", -0.1 * ureg.nV, 10 * ureg.nV)
    electronics.digitizer.set_channel_voltage_range("FSC", -0.1 * ureg.nV, 14 * ureg.nV)
    collection.populations = []

    for size in sizes:
        beads = microbeads(
            name=f"{size} nm",
            diameter=distributions.Normal(
                mean=size * ureg.nm,
                standard_deviation=0.03 * size * ureg.nm,
                low_cutoff=0.8 * size * ureg.nm,
            ),
            refractive_index=1.39,
            concentration=2e6 * ureg.particle / ureg.mL,
        )
        collection.add_population(beads)

    record = instrument.run(run_time=60 * ureg.ms, random_state=42)

    truth = record.match_ground_truth(detector="SSC", tolerance=0.8 * ureg.us)
    recall = truth.efficiency().loc["130 nm", "Recall"]

    print(
        f"{name}: {validation_blank.number_of_triggers or 0} blank triggers in 20 ms, "
        f"5 µm recall {large_truth.summary()['Recall']:.1%}, 130 nm recall {recall:.1%}"
    )
    results[name] = truth


# %%
# **Which peaks made it through the trigger?** Each point pairs two measured
# ADC heights from the same window. Color identifies the simulated diameter of
# a unique SSC match. Gray points include ambiguous and unmatched windows.

figure, (left, right) = panels(sharex=True, sharey=True)
results["Cell setup"].plot_peaks(
    x="FSC", y="SSC", color="Diameter", panel=left, title="Cell setup · NA 0.55", scatter_size=5
)
results["Clean optics"].plot_peaks(
    x="FSC", y="SSC", color="Diameter", panel=right, title="Clean optics · NA 0.80", scatter_size=5
)
figure.update_coloraxes(
    cmin=85e-9,
    cmax=235e-9,
    colorbar_title="Diameter (nm)",
    colorbar_tickvals=np.array(sizes) * 1e-9,
    colorbar_ticktext=sizes,
)

figure.show()

# %%
# **Count what the scatter plots omit.** Recall divides one-to-one SSC matches
# within 0.8 µs by all arrivals in that population, including particles that
# never triggered. The mixed sample contains 120 arrivals per nominal size
# with 3% diameter variation. An early threshold crossing or a shared window
# can cost matches even for bright particles.

figure, (axis,) = panels(columns=1)

for name, truth in results.items():
    by_size = truth.efficiency().loc[[f"{size} nm" for size in sizes]]
    axis.series(sizes, 100 * by_size["Recall"], name=name, mode="lines+markers")

axis.reference(axis="x", start=130, color="#64748b", dash="dash")
axis.axes(
    title="Which arrivals produced a matched SSC peak?",
    xlabel="Nominal diameter (nm)",
    ylabel="Matched arrivals (%)",
    xticks=sizes,
    ylim=(-3, 104),
)

figure.show()

# %%
# Compare the two wide-aperture designs with high and low background. The
# collector admits the same particle signal in both cases. Extra background
# light increases fluctuations and raises the threshold set on the blank.
# See `A Systematic Approach to Improve Scatter Sensitivity <https://pubmed.ncbi.nlm.nih.gov/32017331/>`_
# for an experimental comparison of optical designs.
