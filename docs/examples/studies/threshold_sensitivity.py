"""
Threshold sensitivity
=====================

This tutorial investigates how discriminator threshold affects event recovery
for weak signals close to baseline noise.
"""

import matplotlib.pyplot as plt
import pandas as pd
from FlowCyPy.digital_processing import DigitalProcessing, discriminator, peak_locator
from FlowCyPy.fluidics import distributions, populations
from FlowCyPy.systems.cytek import aurora
from FlowCyPy.units import ureg

# %%
# Load the weakly scattering sample
# ---------------------------------
instrument = aurora(optical_power=25 * ureg.milliwatt)
scatterer_collection = instrument.fluidics.scatterer_collection
medium_refractive_index = distributions.Delta(1.33)
diameter_distribution = distributions.RosinRammler(
    scale=100 * ureg.nanometer,
    shape=12,
)
refractive_index_distribution = distributions.Normal(
    mean=1.40,
    standard_deviation=0.002,
    low_cutoff=1.33,
)
sampling_method = populations.ExplicitModel()
population = populations.SpherePopulation(
    name="Near-threshold population",
    medium_refractive_index=medium_refractive_index,
    concentration=1e10 * ureg.particle / ureg.milliliter,
    diameter=diameter_distribution,
    refractive_index=refractive_index_distribution,
    sampling_method=sampling_method,
)

scatterer_collection.add_population(population)

scatterer_collection.dilute(100)

# %%
# Sweep the discriminator threshold
# ---------------------------------
# Acquire the particles and analog noise once so each threshold sees the same
# waveform. Count known arrivals in the resulting trigger windows.
acquisition = instrument.acquire(
    run_time=1 * ureg.millisecond,
    random_state=42,
)
threshold_values = ["2sigma", "3sigma", "4sigma", "5sigma"]
window_counts = []
records = {}

for threshold_value in threshold_values:
    trigger_window = discriminator.DynamicWindow(
        trigger_channel="SSC",
        threshold=threshold_value,
        pre_buffer=40,
        post_buffer=40,
        max_triggers=-1,
    )
    peak_algorithm = peak_locator.GlobalPeakLocator()
    digital_processing = DigitalProcessing(
        discriminator=trigger_window,
        peak_locator=peak_algorithm,
    )

    run_record = acquisition.process(digital_processing=digital_processing)

    records[threshold_value] = run_record
    occupancy = run_record.coincidence_statistics()
    window_counts.append({
        "Threshold": threshold_value,
        "Captured arrivals": occupancy["DetectedEvents"],
        "Empty windows": occupancy["EmptySegments"],
        "Total windows": occupancy["TotalTriggerSegments"],
    })

summary = pd.DataFrame(window_counts).set_index("Threshold")
print(summary.to_string())

# %%
# Inspect the 3σ trigger windows
# ------------------------------
# The table summarizes the full millisecond. Zoom in on the first 100 µs
# of the digitized segments to see which parts of the waveform were captured.

representative = records["3sigma"]
figure = representative.plot_digital(include_scatterer=False, title="Triggered segments at 3σ")
time_unit = representative.signal.digital.attrs["units"]["Time"]
figure.axes[0].set_xlim(0, (100 * ureg.microsecond).m_as(time_unit))
plt.show()
