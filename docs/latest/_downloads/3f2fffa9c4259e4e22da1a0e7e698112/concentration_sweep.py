"""
Concentration and coincidence
=============================

How often does one trigger window contain several particle arrivals? Compare
four concentrations on the Aurora preset and inspect the same 100 µs interval
from each acquisition.
"""

import matplotlib.pyplot as plt
import pandas as pd
from FlowCyPy.fluidics import distributions, populations
from FlowCyPy.systems.cytek import aurora
from FlowCyPy.units import ureg

# %%
# Sweep concentration on the Aurora preset
# ----------------------------------------
# Each acquisition uses the same side-scatter trigger and a fresh sample.

medium_refractive_index = distributions.Delta(1.33)
diameter_distribution = distributions.RosinRammler(
    scale=120 * ureg.nanometer,
    shape=8,
)
refractive_index_distribution = distributions.Normal(
    mean=1.44,
    standard_deviation=0.002,
    low_cutoff=1.33,
)

concentration_values = [1e8, 5e8, 1e9, 5e9]

traces = []
window_counts = []

for concentration_value in concentration_values:
    instrument = aurora(optical_power=100 * ureg.milliwatt)

    sampling_method = populations.ExplicitModel()
    population = populations.SpherePopulation(
        name=f"{concentration_value:.0e} particles_per_mL",
        medium_refractive_index=medium_refractive_index,
        concentration=concentration_value * ureg.particle / ureg.milliliter,
        diameter=diameter_distribution,
        refractive_index=refractive_index_distribution,
        sampling_method=sampling_method,
    )

    instrument.fluidics.scatterer_collection.add_population(population)
    run_record = instrument.run(run_time=1 * ureg.millisecond, random_state=42)
    occupancy = run_record.coincidence_statistics()
    window_counts.append({
        "Particles/mL": concentration_value,
        "Trigger windows": occupancy["TotalTriggerSegments"],
        "Empty windows": occupancy["EmptySegments"],
        "Single-arrival windows": occupancy["SingleEventSegments"],
        "Multiple-arrival windows": occupancy["CoincidentSegments"],
    })
    traces.append(run_record.signal.analog)

print(pd.DataFrame(window_counts).set_index("Particles/mL").to_string())

# %%
# Inspect pulse overlap
# ---------------------
# At the highest concentration, the overlapping pulses keep the SSC voltage
# elevated. Read the trigger count alongside the trace: even a window count
# of zero can occur while many particles are passing the detector.

figure, axes = plt.subplots(2, 2, sharex=True, sharey=True, layout="constrained")
for axis, concentration, trace in zip(axes.flat, concentration_values, traces, strict=True):
    time = trace["Time"].m_as("microsecond")
    window = time <= 100
    axis.plot(time[window], trace["SSC"].m_as("microvolt")[window])
    axis.set_title(f"{concentration:.0e} particles/mL")
figure.supxlabel("Time (µs)")
figure.supylabel("Side-scatter voltage (µV)")
plt.show()
