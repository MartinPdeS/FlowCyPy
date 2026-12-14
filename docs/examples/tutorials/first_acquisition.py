"""
From a bead mixture to a scatter plot
=====================================

Can two bead sizes be distinguished in a single measurement? Run a simulated
sample and compare what the detector records with the known bead identities.

The diameters are nominal. Use an illustrative 4.5% diameter CV with a lower
cutoff at 80% of the mean. Enable shot noise and relative intensity noise.
"""

import matplotlib.pyplot as plt
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.fluidics import distributions
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.units import ureg

# %%
# Start with a preset and two bead sizes
# --------------------------------------
# Give both populations the same material and concentration. The absolute
# trigger is illustrative. Use a blank to set it for a quantitative study.
instrument = facs_canto(
    optical_power=200 * ureg.mW,
    threshold=0.4 * ureg.nV,
    background_power=0.1 * ureg.nW,
    include_rin_noise=True,
    include_shot_noise=True,
)
diameters_nm = (90, 110)
for size in diameters_nm:
    beads = microbeads(
        name=f"{size} nm",
        diameter=distributions.Normal(
            mean=size * ureg.nm,
            standard_deviation=0.045 * size * ureg.nm,
            low_cutoff=0.8 * size * ureg.nm,
        ),
        refractive_index=1.39,
        concentration=1e7 * ureg.particle / ureg.mL,
    )
    instrument.fluidics.scatterer_collection.add_population(beads)

record = instrument.run(run_time=35 * ureg.ms, random_state=42)
print("Arrivals", record.number_of_scatterers)
print("Trigger windows", record.number_of_triggers)

# %%
# Compare the measurement with the simulation labels
# ---------------------------------------------------
# This preset returns one maximum per channel per window. Join the two
# heights by segment and peak rank. Assign a bead identity only when the
# window contains one arrival and the forward peak matches within 0.5 µs.
peaks = record.peaks.get_flattened_dataframe().set_index(["SegmentID", "PeakID"])
truth = record.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
occupancy = truth.events.groupby("TriggerID").size()
single = peaks.index.get_level_values("SegmentID").isin(occupancy[occupancy == 1].index)
labels = truth.peaks["Population"].reindex(peaks.index).where(single).fillna("Unassigned")

# %%
figure, axes = plt.subplots(1, 2, sharex=True, sharey=True, figsize=(10, 4), layout="constrained")
axes[0].scatter(peaks["forward-H"], peaks["side-H"], s=12, color="#243e60", alpha=0.45)
axes[0].set_title(f"Recorded peaks · {len(peaks)} windows", loc="left")
axes[1].set_title("Same peaks with arrival labels", loc="left")
for name, color, marker in [
    (f"{diameters_nm[0]} nm", "#007f7a", "o"),
    (f"{diameters_nm[1]} nm", "#b54a19", "^"),
    ("Unassigned", "#56637a", "x"),
]:
    subset = peaks.loc[labels == name]
    axes[1].scatter(
        subset["forward-H"],
        subset["side-H"],
        color=color,
        marker=marker,
        s=24,
        alpha=0.75,
        label=f"{name} ({len(subset)})",
    )
for axis in axes:
    axis.set_xlabel("Forward peak (ADC counts)")
    axis.spines[["top", "right"]].set_visible(False)
    axis.set_axisbelow(True)
    axis.grid(color="#e4ebee")
axes[0].set_ylabel("Side peak (ADC counts)")
axes[1].legend(frameon=False, loc="upper left")
plt.show()

# %%
# Compare the number of unassigned windows with the difference between
# arrivals and triggers. These counts need not agree. One window can contain
# several arrivals, and a particle can also pass without triggering at all.
