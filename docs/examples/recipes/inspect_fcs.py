"""
Inspect measured peaks after FCS conversion
===========================================

Read stored event values with FCSBridge. Check the numeric range before choosing an
axis transform. An inverse hyperbolic sine axis retains negative areas.

For a standalone run put :download:`the Cytek peak table
</../data/cytek_rosetta_beads.csv>` beside the script. This example converts measured
CSV values into FCS. It cannot reconstruct missing instrument metadata.
"""

from FlowCyPy.plotting import panels
from FlowCyPy.plotting.distributions import histogram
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

figure, (left, right) = panels(rows=1, columns=2)

for axis, name in [(left, "FSC-H"), (right, "SSC-A")]:
    values = data[name]
    axis.add(
        histogram(
            values=np.arcsinh(values / 1000),
            edges=np.histogram_bin_edges(np.arcsinh(values / 1000), bins=65),
            showlegend=False,
        )
    )
    axis.axes(
        title=f"{name} · {(values <= 0).sum()} nonpositive",
        xlabel=f"asinh({name} / 1000)",
        ylabel="Events",
    )

figure.show()
