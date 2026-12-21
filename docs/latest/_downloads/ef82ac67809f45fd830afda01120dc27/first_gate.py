"""
Draw and evaluate your first gate
=================================

Choose a fixed rectangular gate from controls. Apply it to a new mixture with known
identities.

The gate uses the 2nd and 98th percentiles on each control channel. Count only
single-arrival matches as confirmed targets. Unresolved windows remain in the purity
denominator.

The diameters are nominal. Use an illustrative 4.5% diameter CV with a lower
cutoff at 80% of the mean. Enable shot noise and relative intensity noise.
"""

from FlowCyPy.plotting import panels
import numpy as np
import pandas as pd
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.fluidics import distributions

# %%
# Fix the detector ranges so the same ADC counts represent the same
# voltage in both acquisitions.

arrivals_by_run = []
records = []
tables = []

for seed, diameters in [(31, (110,)), (47, (90, 110))]:
    instrument = facs_canto(
        optical_power=200 * ureg.mW,
        background_power=0.1 * ureg.nW,
        threshold=0.4 * ureg.nV,
        include_rin_noise=True,
        include_shot_noise=True,
    )

    adc = instrument.opto_electronics.digitizer
    adc.use_auto_range = False  # Keep the ADC scale fixed across runs.
    adc.set_channel_voltage_range("forward", -2 * ureg.nV, 18 * ureg.nV)
    adc.set_channel_voltage_range("side", -2 * ureg.nV, 18 * ureg.nV)

    sample = instrument.fluidics.scatterer_collection

    for diameter_nm in diameters:
        diameter = distributions.Normal(
            mean=diameter_nm * ureg.nm,
            standard_deviation=0.045 * diameter_nm * ureg.nm,
            low_cutoff=0.8 * diameter_nm * ureg.nm,
        )

        beads = microbeads(
            name=str(diameter_nm),
            diameter=diameter,
            refractive_index=1.39,
            concentration=1e7 * ureg.particle / ureg.mL,
        )
        sample.add_population(beads)

    result = instrument.run(run_time=35 * ureg.ms, random_state=seed)

    truth = result.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
    points = result.peaks.get_flattened_dataframe().set_index(["SegmentID", "PeakID"])
    points["identity"] = truth.population_labels().fillna("Unassigned")
    points.loc[truth.peaks["WindowArrivals"] > 1, "identity"] = "Multiple"

    arrivals_by_run.append(truth.events)
    records.append(result)
    tables.append(points)

# %%
# Set the gate on the 110 nm control, then score the independent mixture.

control_record, mixture_record = records

controls, points = tables
arrivals = arrivals_by_run[1]

features = ["forward-H", "side-H"]
low, high = np.percentile(controls[features], [2, 98], axis=0)

inside = ((points[features] >= low) & (points[features] <= high)).all(axis=1)
targets = points.identity == "110"
recovered = int((targets & inside).sum())

print(pd.crosstab(points.identity, inside))
print(
    "Purity",
    recovered / inside.sum(),
    "Recovery",
    recovered / (arrivals["Population"] == "110").sum(),
)

# %%
# Calculate purity and recovery using the correct denominators.

figure, (left, right) = panels(rows=1, columns=2, sharex=True, sharey=True)
control_record.plot_peaks(x="forward", y="side", panel=left, title="110 nm control")
mixture_record.plot_peaks(x="forward", y="side", panel=right, title="Held-out mixture")

for axis in (left, right):
    axis.shape(
        type="rect", x0=low[0], x1=high[0], y0=low[1], y1=high[1], line_color="#183957", line_width=2
    )

figure.show()
