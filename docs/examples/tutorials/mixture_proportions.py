"""
Build a mixture with known proportions
======================================

Set unequal concentrations for two populations. Trace the population labels through
the event collection. Give each size an illustrative 4.5% diameter CV.

Matched fractions use only assigned peaks. Print the absolute counts before comparing
proportions.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.fluidics import distributions


instrument = facs_canto(
    optical_power=200 * ureg.mW,
    background_power=0.1 * ureg.nW,
    threshold=0.4 * ureg.nV,
    include_rin_noise=True,
    include_shot_noise=True,
)
weights = np.array([3, 1])
for size, weight in zip([70, 110], weights, strict=True):
    beads = microbeads(
        name=f"{size} nm",
        diameter=distributions.Normal(
            mean=size * ureg.nm,
            standard_deviation=0.045 * size * ureg.nm,
            low_cutoff=0.8 * size * ureg.nm,
        ),
        refractive_index=1.39,
        concentration=weight * 1e7 * ureg.particle / ureg.mL,
    )
    instrument.fluidics.scatterer_collection.add_population(beads)
result = instrument.run(run_time=25 * ureg.ms, random_state=42)
truth = result.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
counts = truth.events.groupby("Population", sort=False).Matched.agg(["size", "sum"])

# %%
# Determine whether the acquired mixture preserves the original composition.

figure, axis = plt.subplots(figsize=(7, 3.8), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

for index, values in enumerate([weights, counts["size"].to_numpy(), counts["sum"].to_numpy()]):
    start = 0
    for j, value in enumerate(values / values.sum()):
        axis.barh(
            index,
            value,
            left=start,
            color=colors[j],
            height=0.62,
            label=counts.index[j] if index == 0 else None,
        )
        if value > 0.08:
            axis.text(
                start + value / 2,
                index,
                f"{value:.0%}",
                color="white",
                ha="center",
                va="center",
                weight="bold",
            )
        start += value
axis.set(
    yticks=[0, 1, 2],
    yticklabels=["Stock", f"Arrivals ({len(truth.events)})", f"Matched ({truth.summary()['Matched']})"],
    xlabel="Share of each total",
    title="Population composition through the acquisition",
    xlim=(0, 1),
)

axis.legend(ncol=2, loc="upper center", bbox_to_anchor=(0.5, -0.17), frameon=False)
plt.show()

# %%
# Locate the two components in the recorded windows. A window containing
# several particles can have a matched peak, so distinguish it from a
# single-arrival match when interpreting the population fractions above.
peaks = result.peaks.get_flattened_dataframe().set_index(["SegmentID", "PeakID"])
occupancy = truth.events.TriggerID.value_counts()
single = peaks.index.get_level_values("SegmentID").isin(occupancy[occupancy == 1].index)
labels = truth.peaks.Population.reindex(peaks.index).where(single).fillna("Ambiguous")
figure, axis = plt.subplots(figsize=(7, 4.2), layout="constrained")
for label, color in zip(["Ambiguous", "70 nm", "110 nm"], ["#8896a8", *colors[:2]], strict=True):
    rows = peaks.loc[labels == label]
    axis.scatter(
        rows["forward-H"],
        rows["side-H"],
        color=color,
        s=13,
        alpha=0.52,
        edgecolors="none",
        label=f"{label} ({len(rows)})",
    )
axis.set(
    title="Recorded mixture by window identity",
    xlabel="Forward height (counts)",
    ylabel="Side height (counts)",
)
axis.legend(frameon=False, loc="upper left")
axis.spines[["top", "right"]].set_visible(False)
plt.show()
