"""
Inspect measured peaks after FCS conversion
===========================================

Read stored event values with FCSBridge. Check the numeric range before choosing an
axis transform. An inverse hyperbolic sine axis retains negative areas.

For a standalone run put :download:`the Cytek peak table
</../data/cytek_rosetta_beads.csv>` beside the script. This example converts measured
CSV values into FCS. It cannot reconstruct missing instrument metadata.
"""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from FlowCyPy.io import read_fcs, write_fcs
from pathlib import Path
from tempfile import TemporaryDirectory


directory = Path(globals().get("__file__", "example.py")).resolve().parent
data_path = directory / "cytek_rosetta_beads.csv"
if not data_path.is_file():
    data_path = directory.parents[1] / "data" / data_path.name
measured = pd.read_csv(data_path)

with TemporaryDirectory() as directory:
    path = Path(directory) / "measured.fcs"
    features = measured[["FSC-H", "SSC-H", "FSC-A", "SSC-A"]]
    write_fcs(path=path, data=features, preserve_dtype=True)
    data = read_fcs(path=path).to_dataframe()
print(data.describe().T)

# %%
# Decide which transformations or channel mappings still need to be applied.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

for axis, name in [(left, "FSC-H"), (right, "SSC-A")]:
    values = data[name]
    axis.hist(np.arcsinh(values / 1000), bins=65, edgecolor="white", lw=0.4)
    axis.set(
        title=f"{name} · {(values <= 0).sum()} nonpositive",
        xlabel=f"asinh({name} / 1000)",
        ylabel="Events",
    )

plt.show()
