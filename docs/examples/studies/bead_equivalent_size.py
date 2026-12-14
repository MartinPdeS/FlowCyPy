"""
What size would a bead calibration assign to a vesicle?
=======================================================

Build a scatter-to-diameter curve for reference beads. Apply it to spheres of known
lower refractive index and compare with truth.

The dotted line is the signal of a 120 nm low-index sphere. This optical calibration
neglects electronic noise and masks values outside the first increasing branch.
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


sizes = np.linspace(30, 200, 171)
reference = collected_power(diameter=sizes, index=1.59)
low_index = collected_power(diameter=sizes, index=1.39)
# Use only the first increasing branch to obtain a unique calibration.
end = next(iter(np.flatnonzero(np.diff(reference) <= 0) + 1), len(sizes))
equivalent = np.interp(low_index, reference[:end], sizes[:end], left=np.nan, right=np.nan)
print("Outside calibration", np.count_nonzero(~np.isfinite(equivalent)))

# %%
# Quantify material-dependent bias. Mark ambiguous or out-of-range inversions instead of
# extrapolating.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

left.semilogy(sizes, reference, label="Index 1.59")
left.semilogy(sizes, low_index, label="Index 1.39")
left.axhline(low_index[90], ls=":", color=colors[4])
left.set(title="Same detector · 488 nm", xlabel="True diameter (nm)", ylabel="Side scatter (pW)")
left.legend(frameon=False)
right.plot(sizes, equivalent - sizes)
right.axhline(0, color=colors[4], ls="--")
right.set(
    title="Lower-index sample",
    xlabel="True diameter (nm)",
    ylabel="Bead-equivalent minus true size (nm)",
)

plt.show()
