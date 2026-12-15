"""
Does a scatter cluster correspond to a real population?
=======================================================

Fit clusters on a training sample. Resolve cluster labels with training identities and score an
independent mixture using arrival truth.

Assign cluster names by training-set agreement. Report windows with multiple arrivals
or no match separately.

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
from scipy.cluster.vq import kmeans2, vq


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


training, _ = bead_table(seed=32, sizes=[90, 110])
test, _ = bead_table(seed=99, sizes=[90, 110])
training = pd.DataFrame(training)
test = pd.DataFrame(test)
features = ["forward-H", "side-H"]
center = training[features].mean()
scale = training[features].std()
data = ((training[features] - center) / scale).to_numpy()
centroids, groups = kmeans2(data, np.percentile(data, [25, 75], axis=0), minit="matrix", iter=30)
names = np.array(["90", "110"])
agreement = np.sum(names[groups] == training.identity.to_numpy())
if np.sum(names[1 - groups] == training.identity.to_numpy()) > agreement:
    names = names[::-1]
test["cluster"] = names[vq(((test[features] - center) / scale).to_numpy(), centroids)[0]]
table = pd.crosstab(test.identity, test.cluster).reindex(
    index=["90", "110", "Multiple", "Unassigned"], columns=["90", "110"], fill_value=0
)

# %%
# Cluster labels describe detected windows. The confusion matrix excludes arrivals without
# a recorded peak.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

for name, rows in test.groupby("cluster"):
    left.scatter(*rows[features].to_numpy().T, label=f"{name} nm", s=12, alpha=0.55)
left.set(
    title="Predictions on a new acquisition",
    xlabel="Forward height (counts)",
    ylabel="Side height (counts)",
)
left.legend(frameon=False)
right.grid(False)
right.imshow(table, cmap="Blues", aspect="auto")
for (i, j), value in np.ndenumerate(table.values):
    right.text(
        j,
        i,
        str(value),
        ha="center",
        va="center",
        color="white" if value > table.values.max() / 2 else "#17324d",
    )
right.set(
    xticks=[0, 1],
    xticklabels=table.columns,
    yticks=range(4),
    yticklabels=table.index,
    title="Held-out window counts",
    xlabel="Predicted size (nm)",
    ylabel="Simulation label",
)

plt.show()
