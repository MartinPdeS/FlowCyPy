"""
Compare simulated scatter with Cytek bead measurements
======================================================

Where do six simulated Rosetta bead sizes fall in the measured forward- and
side-scatter peak-height distribution? Use FlowCyPy's 488 nm Cytek reference preset
and compare both datasets in the same peak-height bins.
"""

from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LogNorm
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
# The reference preset triggers on its SSC channel and measures peaks relative
# to zero using fixed 22-bit digitizer ranges. Its FSC and SSC detectors both
# collect at 0° with different apertures.

record = instrument.run(run_time=100 * ureg.millisecond, random_state=42)
simulated = record.peaks.get_flattened_dataframe()

# %%
# Compare with the measured bead mixture
# --------------------------------------
# For a standalone run, place the :download:`measured peaks </../data/cytek_rosetta_beads.csv>`
# beside the script. Color gives the raw number of peaks in each logarithmic bin.

directory = Path(globals().get("__file__", "example.py")).resolve().parent
data_path = directory / "cytek_rosetta_beads.csv"
if not data_path.is_file():
    data_path = directory.parents[1] / "data" / data_path.name
measured = pd.read_csv(data_path)
bins = (np.geomspace(10, 5e6, 251), np.geomspace(200, 5e6, 251))
counts = [np.histogram2d(data["FSC-H"], data["SSC-H"], bins=bins)[0] for data in (simulated, measured)]
scale = LogNorm(vmin=1, vmax=max(histogram.max() for histogram in counts))
figure, axes = plt.subplots(1, 2, sharex=True, sharey=True, figsize=(10, 4), layout="constrained")
for axis, histogram, title in zip(axes, counts, ("Cytek reference simulation", "Cytek measurement"), strict=True):
    density = axis.pcolormesh(*bins, histogram.T, norm=scale, cmap="turbo")
    axis.set(title=title, xscale="log", yscale="log", xlabel="FSC-H")
axes[0].set_ylabel("SSC-H")
figure.colorbar(density, ax=axes, label="Peaks per bin")
plt.show()
