"""
Import an emission spectrum from CSV
====================================

Read wavelength and intensity columns, check ordering and normalize by integrated
area.


"""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from FlowCyPy.units import ureg
from FlowCyPy.fluorescence import Bandpass
from io import StringIO
from scipy.integrate import cumulative_trapezoid


# Replace this illustrative export with a CSV of photon density per nm.
table = pd.read_csv(
    StringIO("""nm,intensity
480,0
495,2
505,22
510,61
515,93
520,100
527,83
535,59
550,32
570,15
600,4
640,0""")
)
wavelength = table.nm.to_numpy()
density = table.intensity.to_numpy()
assert np.all(np.diff(wavelength) > 0) and np.all(density >= 0)
grid = np.arange(480, 641)
spectrum = np.interp(grid, wavelength, density)
area = cumulative_trapezoid(spectrum, grid, initial=0)
fraction = area / area[-1]
band = Bandpass(center=530 * ureg.nm, width=30 * ureg.nm)
passed = band.transmits(wavelength=grid * ureg.nm)
start, stop = np.flatnonzero(passed)[[0, -1]]

# %%
# Verify that nonuniform wavelength spacing is included in the integral.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

left.plot(grid, spectrum / area[-1])
left.scatter(wavelength, density / area[-1], s=20)
left.fill_between(grid, 0, spectrum / area[-1], where=passed, color=colors[1], alpha=0.3)
left.set(title="Photon spectrum · 530/30 filter", ylabel="Normalized density (1/nm)")
right.plot(grid, 100 * fraction)
right.axvspan(grid[start], grid[stop], alpha=0.15, color=colors[1])
right.set(
    title=f"{fraction[stop] - fraction[start]:.1%} inside the band", ylabel="Cumulative photons (%)"
)
for axis in (left, right):
    axis.set_xlabel("Wavelength (nm)")

plt.show()
