"""
Which collection angles separate two populations best?
======================================================

Vary aperture and collection angle independently for two populations with overlapping
sizes. Hold wavelength, gain and flow fixed.

Use 250 control beads to set a 95th percentile gate, then evaluate 250 fresh pairs.
Interpolate on-axis powers and sample Poisson counts with 20% efficiency, 25
background electrons and a 1 µs exposure. The same evaluation set selects the
displayed extremes.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems import ScatterChannel, ScatterSystem
from FlowCyPy.fluidics.population_events import PopulationEvents
from FlowCyPy.sub_frames.events import EventDataFrame
from FlowCyPy.opto_electronics import ScatteringModel


def collected_power(*, diameter, index, medium=1.33, angle=90, aperture=0.65, wavelength=488, power=20):
    """Evaluate paired on-axis sphere configurations with the sequential scattering model.

    Parameters
    ----------
    diameter, index, medium : array-like
        Broadcastable sphere diameters in nm and particle and medium indices.
    angle, aperture, wavelength, power : float
        Collection angle in degrees, numerical aperture, laser wavelength in nm and power in mW.

    Returns
    -------
    numpy.ndarray
        Optical power in pW with the broadcast input shape, before electronics.
    """
    sizes, indices, media = np.broadcast_arrays(diameter, index, medium)
    frame = EventDataFrame(index=range(sizes.size))
    for coordinate in ("x", "y"):
        frame.set_column(coordinate, np.zeros(sizes.size), unit=ureg.m)
    frame.set_column("Diameter", sizes.ravel(), unit=ureg.nm)
    frame.set_column("RefractiveIndex", indices.ravel(), unit=ureg.RIU)
    frame.set_column("MediumRefractiveIndex", media.ravel(), unit=ureg.RIU)
    block = PopulationEvents(
        dataframe=frame,
        population=None,
        sampling_method=None,
        name="Sweep",
        scatterer_type="SpherePopulation",
        metadata={},
    )
    channel = ScatterChannel(
        name="Scatter", phi_angle=angle * ureg.degree, numerical_aperture=aperture, sampling=400
    )
    system = ScatterSystem(wavelength=wavelength * ureg.nm, channels=(channel,))
    instrument = system(optical_power=power * ureg.mW)
    optics = instrument.opto_electronics
    model = ScatteringModel(source=optics.source, detector=optics.detectors[0])
    model.run([block])
    return frame["Scatter"].m_as("pW").reshape(sizes.shape)


rng = np.random.default_rng(42)
# Convert pW into expected photoelectrons over an illustrative 1 µs exposure.
efficiency = 0.2
background = 25

angles = np.arange(20, 161, 35)
apertures = [0.2, 0.4, 0.6, 0.8]
diameters = rng.normal([180, 205], 15, size=(500, 2))
scores = np.zeros((len(apertures), len(angles)))
responses = {}
grid = np.linspace(110, 275, 45)
for i, aperture in enumerate(apertures):
    for j, angle in enumerate(angles):
        power = collected_power(diameter=grid, index=1.39, angle=angle, aperture=aperture)
        counts = rng.poisson(
            background
            + efficiency * np.interp(diameters, grid, power) * 1e-18 / (6.626e-34 * 3e8 / 488e-9)
        )
        cutoff = np.percentile(counts[:250, 0], 95)
        scores[i, j] = 100 * np.mean(counts[250:, 1] > cutoff)
        responses[i, j] = (counts[250:], cutoff)

# %%
# The extremes include sampling variation. Validate a chosen angle on another run.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

mesh = left.imshow(scores, origin="lower", aspect="auto", cmap="viridis")
left.set(
    xticks=range(len(angles)),
    xticklabels=angles,
    yticks=range(len(apertures)),
    yticklabels=apertures,
    xlabel="Angle (degrees)",
    ylabel="Numerical aperture",
    title="Target acceptance (%)",
)
figure.colorbar(mesh, ax=left)
for color, index in enumerate([scores.argmax(), scores.argmin()]):
    i, j = np.unravel_index(index, scores.shape)
    counts, cutoff = responses[i, j]
    for k, style in enumerate(["--", "-"]):
        right.ecdf(
            counts[:, k] / cutoff,
            ls=style,
            color=colors[color],
            label=f"{angles[j]}° · NA {apertures[i]}" if k else None,
        )
right.axvline(1, color="0.4", lw=1)
right.set(
    xlabel="Photoelectrons / cutoff",
    ylabel="Cumulative fraction",
    title="Target (solid) and control (dashed)",
)
right.legend(frameon=False)

plt.show()
