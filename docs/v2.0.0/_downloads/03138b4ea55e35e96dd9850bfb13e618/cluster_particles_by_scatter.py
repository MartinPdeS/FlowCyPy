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

from FlowCyPy.plotting import panels
import plotly.graph_objects as go
import numpy as np
import pandas as pd
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.fluidics import distributions


def bead_population(*, diameter_nm):
    """Build a bead population with a 4.5% diameter CV.

    Parameters
    ----------
    diameter_nm : int
        Nominal diameter in nanometres.

    Returns
    -------
    SpherePopulation
        Beads at ten million particles per millilitre.
    """
    diameter = distributions.Normal(
        mean=diameter_nm * ureg.nm,
        standard_deviation=0.045 * diameter_nm * ureg.nm,
        low_cutoff=0.8 * diameter_nm * ureg.nm,
    )
    return microbeads(
        name=str(diameter_nm),
        diameter=diameter,
        refractive_index=1.39,
        concentration=1e7 * ureg.particle / ureg.mL,
    )


def bead_table(*, seed):
    """Simulate a sample at fixed detector ranges.

    Parameters
    ----------
    seed : int
        Random seed for the acquisition.

    Returns
    -------
    pandas.DataFrame
        Detected features and simulated identity per window.
    RunRecord
        Acquisition used to plot the paired heights.
    """
    instrument = facs_canto(
        optical_power=200 * ureg.mW,
        background_power=0.1 * ureg.nW,
        threshold=0.4 * ureg.nV,
        include_rin_noise=True,
        include_shot_noise=True,
    )
    adc = instrument.opto_electronics.digitizer
    adc.use_auto_range = False
    adc.set_channel_voltage_range("forward", -2 * ureg.nV, 18 * ureg.nV)
    adc.set_channel_voltage_range("side", -2 * ureg.nV, 18 * ureg.nV)
    sample = instrument.fluidics.scatterer_collection
    large_beads = bead_population(diameter_nm=110)
    small_beads = bead_population(diameter_nm=90)
    sample.add_population(small_beads, large_beads)
    result = instrument.run(run_time=35 * ureg.ms, random_state=seed)
    truth = result.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
    points = result.peaks.get_flattened_dataframe().set_index(["SegmentID", "PeakID"])
    points["identity"] = truth.population_labels().fillna("Unassigned")
    points.loc[truth.peaks["WindowArrivals"] > 1, "identity"] = "Multiple"
    return points, result


training, _ = bead_table(seed=32)
test, test_record = bead_table(seed=99)
training = pd.DataFrame(training)
test = pd.DataFrame(test)
features = ["forward-H", "side-H"]
center = training[features].mean()
scale = training[features].std()
data = ((training[features] - center) / scale).to_numpy()
centroids = np.percentile(data, [25, 75], axis=0)
for _ in range(30):
    groups = np.linalg.norm(data[:, None, :] - centroids, axis=2).argmin(axis=1)
    for index in range(2):
        members = data[groups == index]
        if len(members):
            centroids[index] = members.mean(axis=0)
names = np.array(["90", "110"])
agreement = np.sum(names[groups] == training.identity.to_numpy())
if np.sum(names[1 - groups] == training.identity.to_numpy()) > agreement:
    names = names[::-1]
test_data = ((test[features] - center) / scale).to_numpy()
test["cluster"] = names[np.linalg.norm(test_data[:, None, :] - centroids, axis=2).argmin(axis=1)]
table = pd.crosstab(test.identity, test.cluster).reindex(
    index=["90", "110", "Multiple", "Unassigned"], columns=["90", "110"], fill_value=0
)

# %%
# Cluster labels describe detected windows. The confusion matrix excludes arrivals without
# a recorded peak.

figure, (left, right) = panels(rows=1, columns=2)
test_record.plot_peaks(
    x="forward",
    y="side",
    labels=test["cluster"] + " nm",
    panel=left,
    title="Predictions on a new acquisition",
)
right.add(go.Heatmap(z=np.asarray(table), colorscale="Blues", showscale=False))
right.axes(ylim=(len(table) - 0.5, -0.5))
for (i, j), value in np.ndenumerate(table.values):
    right.note(
        x=j, y=i, text=str(value), font_color="white" if value > table.values.max() / 2 else "#17324d"
    )
right.axes(
    xticks=[0, 1],
    xticklabels=table.columns,
    yticks=range(4),
    yticklabels=table.index,
    title="Held-out window counts",
    xlabel="Predicted size (nm)",
    ylabel="Simulation label",
)

figure.show()
