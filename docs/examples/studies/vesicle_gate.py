"""
What is actually inside my EV gate?
===================================

Define a gate on single-population controls and freeze it. Apply it to a held-out
vesicle and VLDL mixture at several mixing ratios.

The box covers the central 90% of each vesicle control channel. Use the same laser
intensity noise and shot noise settings for the control and the mixture. Multiple arrivals remain
unassigned to a single population.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples import lipoproteins, vesicles


def mixture(*, ratio, seed, cutoff=0):
    """Return peak rows and arrival labels for a VLDL to vesicle stock ratio, seed and cutoff in nm."""
    instrument = facs_canto(
        optical_power=200 * ureg.mW,
        threshold=100 * ureg.pV,
        include_shot_noise=True,
        include_rin_noise=True,
    )
    adc = instrument.opto_electronics.digitizer
    adc.use_auto_range = False
    for name in ("forward", "side"):
        adc.set_channel_voltage_range(name, -0.5 * ureg.nV, 3 * ureg.nV)
    for preset, factor in [(vesicles.exosome, 1), (lipoproteins.vldl, ratio)]:
        if factor == 0:
            continue
        particle = preset(
            concentration=factor * 2e7 * ureg.particle / ureg.mL,
            minimum_diameter=cutoff * ureg.nm,
            maximum_diameter=1000 * ureg.nm,
        )
        if particle.get_effective_concentration().magnitude > 0:
            instrument.fluidics.scatterer_collection.add_population(particle)
    result = instrument.run(run_time=20 * ureg.ms, random_state=seed)
    truth = result.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
    peaks = result.peaks.get_flattened_dataframe().set_index(["SegmentID", "PeakID"])
    peaks["source"] = truth.peaks.Population.fillna("Unmatched")
    occupancy = truth.events.TriggerID.value_counts()
    peaks.loc[
        peaks.index.get_level_values("SegmentID").isin(occupancy[occupancy > 1].index), "source"
    ] = "Multiple"
    return peaks, truth.events


control, _ = mixture(ratio=0, seed=30)
features = ["forward-H", "side-H"]
low, high = np.percentile(control[features], [5, 95], axis=0)
for ratio in [0.5, 2, 5]:
    peaks, events = mixture(ratio=ratio, seed=53)
    gate = ((peaks[features] >= low) & (peaks[features] <= high)).all(axis=1)
    target = peaks.source == "Exosome"
    print("VLDL / vesicle stock ratio", ratio, peaks.loc[gate, "source"].value_counts())
    print("Confirmed target recovery", (target & gate).sum() / (events.Population == "Exosome").sum())

# %%
# Read target recovery and gate composition separately. Use explicit arrivals for both
# populations.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

left.scatter(peaks["forward-H"], peaks["side-H"], color="#314667", s=13, alpha=0.5)
for (name, group), marker in zip(peaks.groupby("source"), ["o", "x", "s", "^"]):
    right.scatter(
        group["forward-H"],
        group["side-H"],
        label=f"{name} ({len(group)})",
        s=16,
        alpha=0.65,
        marker=marker,
    )
for panel, title in [(left, "Observed · 5 VLDL per vesicle"), (right, "Simulated window identity")]:
    panel.add_patch(plt.Rectangle(low, *(high - low), fill=False, edgecolor="black", ls="--"))
    panel.set(title=title, xlabel="Forward height (counts)", ylabel="Side height (counts)")
right.legend(frameon=False, fontsize=8)

plt.show()
