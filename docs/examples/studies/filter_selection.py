"""
Which emission filter gives the cleanest separation?
====================================================

Choose a filter for green beads in a sample containing orange beads of equal
brightness.

Both illustrative single stains supply 50 expected photoelectrons before filtering.
Add five background electrons and use the 99th percentile of the orange Poisson
control as the cutoff. The binned spectra cause steps at band edges.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.fluorescence import Bandpass, Fluorophore
from scipy.stats import poisson

wavelengths = np.array([505, 515, 525, 535, 545, 555, 565, 575, 585]) * ureg.nm
# The cross sections are illustrative values at the 488 nm laser wavelength.
# Both dyes use prompt emission. To model a measured decay, also pass
# lifetime as a time quantity when constructing the fluorophore.
green_dye = Fluorophore(
    name="Green dye",
    absorption_cross_section=2e-20 * ureg.meter**2,
    quantum_yield=0.8,
    emission_wavelengths=wavelengths,
    photon_weights=(8, 15, 35, 25, 10, 5, 2, 0, 0),
)
orange_dye = Fluorophore(
    name="Orange dye",
    absorption_cross_section=1e-20 * ureg.meter**2,
    quantum_yield=0.6,
    emission_wavelengths=wavelengths,
    photon_weights=(0, 0, 2, 4, 7, 15, 28, 30, 14),
)
dyes = [green_dye, orange_dye]

centers = np.arange(505, 581, 5)
widths = [10, 20, 30, 40, 50]
score = np.zeros((len(widths), len(centers)))
fractions = []
for i, width in enumerate(widths):
    for j, center in enumerate(centers):
        band = Bandpass(center=center * ureg.nm, width=width * ureg.nm)
        mask = band.transmits(wavelength=wavelengths)
        green, orange = [np.sum(np.asarray(d.photon_weights)[mask]) for d in dyes]
        if width == 30:
            fractions.append((green, orange))
        score[i, j] = poisson.sf(poisson.ppf(0.99, 5 + 50 * orange), 5 + 50 * green)

# %%
# Look for a region that tolerates small changes in filter center.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

for fraction, dye in zip(np.array(fractions).T, dyes):
    left.step(centers, 100 * fraction, where="mid", label=dye.name)
left.set(title="30 nm passband", ylabel="Photons transmitted (%)")
left.legend(frameon=False)
mesh = right.imshow(
    100 * score,
    origin="lower",
    aspect="auto",
    extent=[502.5, 582.5, 5, 55],
    cmap="viridis",
    vmin=0,
    vmax=100,
)
right.set(title="Green acceptance (%)", ylabel="Full width (nm)")
figure.colorbar(mesh, ax=right)
for axis in [left, right]:
    axis.set_xlabel("Filter center (nm)")

plt.show()
