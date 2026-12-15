"""
Does a stricter size cutoff improve the recovered sample?
=========================================================

Sweep an ideal lower size cutoff on a known vesicle and VLDL mixture. Compare
retained particles before detection with the subset later measured.

An ideal lower cutoff is applied to a 10:1 VLDL and exosome stock. The figure
describes the stock before detection. Check the printed peak labels after dilution
with source noise disabled.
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
        include_shot_noise=False,
        include_rin_noise=False,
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
    result = instrument.run(run_time=5 * ureg.ms, random_state=seed)
    truth = result.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
    peaks = result.peaks.get_flattened_dataframe().set_index(["SegmentID", "PeakID"])
    peaks["source"] = truth.peaks.Population.fillna("Unmatched")
    occupancy = truth.events.TriggerID.value_counts()
    peaks.loc[
        peaks.index.get_level_values("SegmentID").isin(occupancy[occupancy > 1].index), "source"
    ] = "Multiple"
    return peaks, truth.events


unit = ureg.particle / ureg.mL
sizes = np.arange(35, 76)
rows = []
for size in sizes:
    values = []
    for preset, stock in [(vesicles.exosome, 1e8), (lipoproteins.vldl, 1e9)]:
        particle = preset(
            concentration=stock * unit, minimum_diameter=size * ureg.nm, maximum_diameter=1000 * ureg.nm
        )
        values.append(particle.get_effective_concentration().m_as(unit))
    rows.append(values)
target, contaminant = np.array(rows).T
for size in [35, 55, 70]:
    peaks, events = mixture(ratio=10, seed=42, cutoff=size)
    print(size, "nm · after fivefold dilution", peaks.source.value_counts())

# %%
# Identify when purity gains flatten while target loss accelerates. The sharp cutoff is an
# idealization of sample preparation.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

left.plot(sizes, target / 1e6, label="Vesicles")
left.plot(sizes, contaminant / 1e6, "--", label="VLDL")
left.set(title="Retained stock", ylabel="Millions of particles/mL")
right.plot(sizes, 100 * target / (target + contaminant), label="Vesicle fraction", color=colors[2])
right.plot(sizes, 100 * target / 1e8, "--", label="Vesicle yield", color=colors[0])
right.set(title="Composition versus yield", ylabel="Percentage", ylim=(-3, 106))
for panel in (left, right):
    panel.set_xlabel("Minimum retained diameter (nm)")
    panel.axvline(55, color=colors[4], ls=":")
    panel.legend(loc="center right", fontsize=9)

plt.show()
