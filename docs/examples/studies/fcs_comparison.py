"""
Does the same analysis work on simulated and measured FCS data?
===============================================================

Simulate six bead populations and export their peak table. Convert the measured Cytek
CSV to FCS, then read both with FCSBridge.

Put :download:`the measured Cytek table </../data/cytek_rosetta_beads.csv>` beside
the standalone script. Compare the same gates in two FCS tables. The CSV
conversion preserves numbers, not instrument metadata.
"""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from FlowCyPy.units import ureg
from FlowCyPy.io import read_fcs, write_fcs
from pathlib import Path
from tempfile import TemporaryDirectory
from FlowCyPy.fluidics import SampleFlowRate, SheathFlowRate
from FlowCyPy.samples.beads import rosetta_beads
from FlowCyPy.systems import cytek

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

record = instrument.run(run_time=100 * ureg.millisecond, random_state=42)
simulated = record.peaks.get_flattened_dataframe()

directory = Path(globals().get("__file__", "example.py")).resolve().parent
data_path = directory / "cytek_rosetta_beads.csv"
if not data_path.is_file():
    data_path = directory.parents[1] / "data" / data_path.name
measured = pd.read_csv(data_path)

with TemporaryDirectory() as directory:
    path = Path(directory) / "simulation.fcs"
    record.export_fcs(path=path, preserve_dtype=True)
    loaded = read_fcs(path=path).to_dataframe()
    np.testing.assert_array_equal(loaded.to_numpy(), simulated.to_numpy())
    path = Path(directory) / "measurement.fcs"
    write_fcs(path=path, data=measured[["FSC-H", "SSC-H"]], preserve_dtype=True)
    observed = read_fcs(path=path).to_dataframe()

# %%
# Separate file interoperability from physical agreement. Keep ADC scales, acquisition
# metadata and compensation status explicit.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)


# Move the lower SSC threshold while holding the FSC gate fixed. Include
# every FCS row in the denominator, even negative forward heights.
thresholds = np.geomspace(10, 5e6, 200)
for table, label in [(loaded, "Simulated"), (observed, "Measured")]:
    x, y = table["FSC-H"], table["SSC-H"]
    left.scatter(x, y, s=5, linewidths=0, alpha=0.26, rasterized=True, label=label)
    selected = np.sort(y[x.between(1000, 10000)])
    retained = (len(selected) - np.searchsorted(selected, thresholds)) / len(table)
    right.semilogx(thresholds, 100 * retained, lw=2, label=label)
    print(label, "inside forward gate", len(selected), "of", len(table))
left.set_xscale("symlog", linthresh=1000)
left.set_xticks([-10000, 0, 10000, 100000, 1000000])
left.axvspan(1000, 10000, color="#3458ae", alpha=0.12)
left.set(title="Shared forward gate", xlabel="FSC-H (counts)", yscale="log", ylabel="SSC-H (counts)")
right.set(
    title="Inside gate and above threshold",
    xlabel="Lower SSC-H threshold (counts)",
    ylabel="All FCS rows retained (%)",
)
right.legend(frameon=False)
plt.show()
