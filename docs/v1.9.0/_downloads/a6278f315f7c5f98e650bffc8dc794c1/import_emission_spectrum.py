"""
Import an emission spectrum from CSV
====================================

Read wavelength and intensity columns, check ordering and normalize by integrated
area.


"""

from FlowCyPy.plotting import panels, COLORS as colors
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

figure, (left, right) = panels(rows=1, columns=2)

left.series(
    grid,
    spectrum / area[-1],
)
left.series(wavelength, density / area[-1], mode="markers", size=6.0)
left.band(grid, 0, np.where(passed, spectrum / area[-1], 0), color=colors[1], opacity=0.3)
left.axes(title="Photon spectrum · 530/30 filter", ylabel="Normalized density (1/nm)")
right.series(
    grid,
    100 * fraction,
)
right.reference(axis="x", start=grid[start], stop=grid[stop], color=colors[1], opacity=0.15)
right.axes(
    title=f"{fraction[stop] - fraction[start]:.1%} inside the band", ylabel="Cumulative photons (%)"
)
for axis in (left, right):
    axis.axes(xlabel="Wavelength (nm)")

figure.show()
