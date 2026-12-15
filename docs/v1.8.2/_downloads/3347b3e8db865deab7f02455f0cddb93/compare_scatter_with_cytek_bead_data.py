"""
Compare simulated scatter with Cytek bead measurements
======================================================

Where do six simulated Rosetta bead sizes fall in the measured forward- and
side-scatter peak-height distribution? Use FlowCyPy's 488 nm Cytek reference preset
and compare individual peaks on shared axes. The model uses illustrative detector
settings. The measured file has no simulated arrival labels.
"""

from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from FlowCyPy.fluidics import SampleFlowRate, SheathFlowRate
from FlowCyPy.samples.beads import rosetta_beads
from FlowCyPy.systems import cytek
from FlowCyPy.units import ureg

# %%
# Prepare the bead mixture
# ------------------------
# Each size has a 2% diameter CV and a concentration of one million beads/mL.

instrument = cytek.reference(
    optical_power=200 * ureg.milliwatt,
    sample_volume_flow=SampleFlowRate.LOW,
    sheath_volume_flow=SheathFlowRate.LOW,
    threshold="2.8sigma",
)
mixture = rosetta_beads()
instrument.fluidics.scatterer_collection.add_population(*mixture)

# %%
# Acquire and extract peak heights
# --------------------------------
# The reference preset triggers on its SSC channel and measures heights above
# the mean of the window edges. The 0° FSC channel collects through an annular
# aperture and the 90° SSC channel collects over a wider cone.

# Pool four independent acquisitions at the original concentration.
batches = []
matched_batches = []
for seed in range(42, 46):
    record = instrument.run(run_time=100 * ureg.millisecond, random_state=seed)
    peaks = record.peaks.get_flattened_dataframe().set_index(["SegmentID", "PeakID"])
    truth = record.match_ground_truth(detector="SSC", tolerance=1 * ureg.us)
    matched_batches.append(truth.peaks["TimingError"].reindex(peaks.index).notna().to_numpy(dtype=bool))
    batches.append(peaks[["FSC-H", "SSC-H"]].to_numpy())
matched = np.concatenate(matched_batches)
simulated = np.concatenate(batches)

# %%
# Compare with the measured bead mixture
# --------------------------------------
# For a standalone run, place the :download:`measured peaks </../data/cytek_rosetta_beads.csv>`
# beside the script. Each point represents one recorded peak pair.

directory = Path(globals().get("__file__", "example.py")).resolve().parent
data_path = directory / "cytek_rosetta_beads.csv"
if not data_path.is_file():
    data_path = directory.parents[1] / "data" / data_path.name
measured = pd.read_csv(data_path)
# %%
# The measured forward channel includes negative heights. Use a linear
# region around zero and logarithmic tails to retain those events.
# On the simulated side, separate peaks matched to an arrival within 1 µs
# from the remaining triggers. A time match can occur by chance. The
# experimental file contains only recorded events, with no arrival truth.

figure, axes = plt.subplots(1, 2, sharex=True, sharey=True, figsize=(10, 4.5), layout="constrained")
for selected, label, color, alpha in [
    (~matched, "Unmatched", "#78899d", 0.15),
    (matched, "Matched", "#007d79", 0.65),
]:
    axes[0].scatter(
        *simulated[selected].T,
        s=8,
        alpha=alpha,
        color=color,
        linewidths=0,
        label=f"{label} ({selected.sum():,})",
        rasterized=True,
    )
axes[0].legend(loc="upper left", frameon=False, markerscale=2)
axes[1].scatter(
    measured["FSC-H"], measured["SSC-H"], s=5, alpha=0.24, color="#007d79", linewidths=0, rasterized=True
)
axes[0].set_title(f"Simulation · {len(simulated):,} peaks")
axes[1].set_title(f"Cytek measurement · {len(measured):,} peaks")
for axis in axes:
    axis.set_xscale("symlog", linthresh=1000)
    axis.set_xticks([-10000, 0, 10000, 100000, 1000000])
    axis.set(yscale="log", xlabel="FSC-H (counts)")
    axis.spines[["top", "right"]].set_visible(False)
axes[0].set_ylabel("SSC-H (counts)")
plt.show()
