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

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.fluidics import distributions


def bead_table(*, seed, sizes):
    """Return one row per window for a list of bead diameters in nm and an integer seed."""
    instrument = facs_canto(
        optical_power=200 * ureg.mW,
        background_power=0.1 * ureg.nW,
        threshold=0.4 * ureg.nV,
        include_rin_noise=True,
        include_shot_noise=True,
    )
    adc = instrument.opto_electronics.digitizer
    adc.use_auto_range = False
    for name in ("forward", "side"):
        adc.set_channel_voltage_range(name, -2 * ureg.nV, 18 * ureg.nV)
    for size in sizes:
        sample = microbeads(
            name=str(size),
            diameter=distributions.Normal(
                mean=size * ureg.nm,
                standard_deviation=0.045 * size * ureg.nm,
                low_cutoff=0.8 * size * ureg.nm,
            ),
            refractive_index=1.39,
            concentration=1e7 * ureg.particle / ureg.mL,
        )
        instrument.fluidics.scatterer_collection.add_population(sample)
    result = instrument.run(run_time=35 * ureg.ms, random_state=seed)
    truth = result.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
    points = result.peaks.get_flattened_dataframe().set_index(["SegmentID", "PeakID"])
    points["identity"] = truth.peaks.Population.fillna("Unassigned")
    mixed = truth.events.TriggerID.value_counts()
    points.loc[points.index.get_level_values("SegmentID").isin(mixed[mixed > 1].index), "identity"] = (
        "Multiple"
    )
    return points, truth.events


controls, _ = bead_table(seed=31, sizes=[110])
features = ["forward-H", "side-H"]
low, high = np.percentile(controls[features], [2, 98], axis=0)
points, arrivals = bead_table(seed=47, sizes=[90, 110])
inside = ((points[features] >= low) & (points[features] <= high)).all(axis=1)
targets = points.identity == "110"
recovered = int((targets & inside).sum())
print(pd.crosstab(points.identity, inside))
print("Purity", recovered / inside.sum(), "Recovery", recovered / (arrivals.Population == "110").sum())

# %%
# Calculate purity and recovery using the correct denominators.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

for axis, frame, title in [(left, controls, "110 nm control"), (right, points, "Held-out mixture")]:
    axis.scatter(frame["forward-H"], frame["side-H"], s=12, alpha=0.6)
    axis.add_patch(plt.Rectangle(low, *(high - low), fill=False, edgecolor=colors[1], lw=2))
    axis.set(title=title, xlabel="Forward height (counts)", ylabel="Side height (counts)")
left.sharex(right)
left.sharey(right)

plt.show()
