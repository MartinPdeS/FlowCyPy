"""
Interpret a peak-height histogram
=================================

Extract one channel of a single bead sample. Calculate the median, central interval
and coefficient of variation. Use a nominal diameter of 100 nm and an illustrative
4.5% diameter CV. Compare the upper tail with the number of arrivals per window.

The CV is the sample standard deviation divided by the mean. This distribution
describes triggered windows and can include coincidences.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.fluidics import distributions


instrument = facs_canto(
    optical_power=200 * ureg.mW,
    threshold=0.4 * ureg.nV,
    background_power=0.1 * ureg.nW,
    include_rin_noise=True,
)
sample = microbeads(
    name="Reference",
    diameter=distributions.Normal(
        mean=100 * ureg.nm, standard_deviation=4.5 * ureg.nm, low_cutoff=80 * ureg.nm
    ),
    refractive_index=1.39,
    concentration=2e7 * ureg.particle / ureg.mL,
)
instrument.fluidics.scatterer_collection.add_population(sample)

record = instrument.run(run_time=40 * ureg.ms, random_state=42)

height = record.peaks.xs("forward", level="Detector")["Height"].to_numpy()
low, median, high = np.percentile(height, [10, 50, 90])
cv = height.std(ddof=1) / height.mean()

# %%
# Explain what the spread means and how a clipped tail would change it.

figure, (axis, right) = plt.subplots(1, 2, figsize=(10, 4), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)


axis.axvspan(low, high, color=colors[0], alpha=0.12, label="Central 80%")
axis.hist(height, bins="fd", color=colors[0], edgecolor="white")
axis.axvline(median, color=colors[1], lw=2, label=f"Median {median:,.0f}")
axis.set(title=f"{len(height)} peaks · CV {cv:.1%}", xlabel="Forward height (counts)", ylabel="Windows")
axis.legend(frameon=False, fontsize=9)
truth = record.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
pairs = record.peaks.get_flattened_dataframe()
occupancy = pairs["SegmentID"].map(truth.events.TriggerID.value_counts()).fillna(0)
for selected, label in [(occupancy <= 1, "At most one arrival"), (occupancy > 1, "Multiple arrivals")]:
    group = pairs.loc[selected]
    right.scatter(
        group["forward-H"],
        group["side-H"],
        s=12,
        alpha=0.55,
        linewidths=0,
        label=f"{label} ({len(group)})",
    )
right.set(
    title="What contributes to the tail?",
    xlabel="Forward height (counts)",
    ylabel="Side height (counts)",
)
right.legend(frameon=False, fontsize=9)
plt.show()
