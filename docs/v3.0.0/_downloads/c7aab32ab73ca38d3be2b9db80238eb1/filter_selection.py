"""
Which emission filter gives the cleanest separation?
====================================================

Choose a filter for green beads in a sample containing orange beads of equal
brightness.

Both illustrative single stains supply 50 expected photoelectrons before filtering.
Add five background electrons and use the 99th percentile of the orange Poisson
control as the cutoff. The binned spectra cause steps at band edges.
"""

from FlowCyPy.plotting import panels
import plotly.graph_objects as go
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.fluorescence import Bandpass, Fluorophore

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
# Means here are at most 55 photons. The tail above 200 is negligible.
counts = np.arange(201)
log_factorial = np.cumsum(np.log(np.maximum(counts, 1)))

for i, width in enumerate(widths):
    for j, center in enumerate(centers):
        band = Bandpass(center=center * ureg.nm, width=width * ureg.nm)
        mask = band.transmits(wavelength=wavelengths)
        green, orange = [np.sum(np.asarray(d.photon_weights)[mask]) for d in dyes]
        if width == 30:
            fractions.append((green, orange))
        means = 5 + 50 * np.array([orange, green])[:, None]
        probabilities = np.exp(counts * np.log(means) - means - log_factorial)
        cutoff = np.searchsorted(probabilities[0].cumsum(), 0.99)
        score[i, j] = probabilities[1, cutoff + 1:].sum()

# %%
# Look for a region that tolerates small changes in filter center.

figure, (left, right) = panels(rows=1, columns=2)

for fraction, dye in zip(np.array(fractions).T, dyes):
    left.series(centers, 100 * fraction, name=dye.name, shape="hvh")

left.axes(title="30 nm passband", ylabel="Photons transmitted (%)")
mesh = right.add(
    go.Heatmap(
        x=centers,
        y=widths,
        z=np.asarray(100 * score),
        colorscale="viridis",
        zmin=0,
        zmax=100,
        showscale=True,
    )
)
right.axes(title="Green acceptance (%)", ylabel="Full width (nm)")

for axis in [left, right]:
    axis.axes(xlabel="Filter center (nm)")

figure.show()
