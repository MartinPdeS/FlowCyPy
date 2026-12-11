"""
Simulate a two-size bead mixture
================================

Run a 488 nm FACSCanto simulation with 350 nm and 400 nm beads. Compare a
short view of the forward-scatter waveform with paired peak heights from
the full acquisition.
"""

# %%
import matplotlib.pyplot as plt
from FlowCyPy.fluidics import distributions, populations
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.units import ureg

instrument = facs_canto(
    optical_power=200 * ureg.milliwatt,
    threshold=35 * ureg.microvolt,
    include_shot_noise=False,
    include_rin_noise=False,
)
bead_index = distributions.Delta(value=1.59)
for diameter_nm in (350, 400):
    diameter = distributions.Delta(value=diameter_nm * ureg.nanometer)
    beads = populations.SpherePopulation(
        name=f"{diameter_nm} nm beads",
        concentration=5e7 * ureg.particle / ureg.milliliter,
        diameter=diameter,
        refractive_index=bead_index,
        medium_refractive_index=1.33,
    )
    instrument.fluidics.scatterer_collection.add_population(beads)

record = instrument.run(run_time=400 * ureg.microsecond, random_state=42)

# %%
waveform = record.signal.analog
time_us = waveform["Time"].m_as("microsecond")
forward_mv = waveform["forward"].m_as("millivolt")
peaks = record.peaks.get_flattened_dataframe()

figure, (trace_axis, scatter_axis) = plt.subplots(
    1, 2, figsize=(10.5, 3.8), width_ratios=(1.35, 1), layout="constrained"
)
trace_axis.plot(time_us, forward_mv, color="#263b59", linewidth=1.4)
trace_axis.set(
    title="Forward-scatter waveform", xlabel="Time (µs)", ylabel="Voltage (mV)",
    xlim=(0, 100),
)
for events, color, marker in zip(
    record.event_collection.to_dataframes(), ("#087f8c", "#b44c29"), ("o", "D"), strict=True
):
    arrival_times_us = events["Time"].m_as("microsecond")
    trace_axis.scatter(
        arrival_times_us, [0.94] * len(events), label=events.attrs["Name"],
        transform=trace_axis.get_xaxis_transform(), color=color, marker=marker, s=22,
    )
trace_axis.legend(loc="lower right", frameon=False, ncols=2, fontsize=9)

scatter_axis.scatter(
    peaks["forward-H"], peaks["side-H"],
    color="#087f8c", edgecolors="white", linewidths=0.6, s=53, alpha=0.82,
)
scatter_axis.set(
    title=f"Paired peaks · {len(peaks)} trigger windows",
    xlabel="Forward-scatter peak (ADC counts)", ylabel="Side-scatter peak (ADC counts)",
)
for axis in (trace_axis, scatter_axis):
    axis.grid(alpha=0.22)
    axis.set_axisbelow(True)

figure.suptitle("From bead arrivals to scatter peaks", fontsize=17, fontweight="semibold")
plt.show()
