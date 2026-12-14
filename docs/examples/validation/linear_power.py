"""
Test power scaling in a linear model
====================================

Disable noise, hold particle position fixed and sweep source power before
digitization.

Hold the scattering geometry and material fixed. In this calculation optical power is
proportional to squared incident field. The tolerance only allows floating-point
discrepancies.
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


powers = np.geomspace(1, 200, 9)
sizes = np.array([80, 120, 160])
signals = np.array([collected_power(diameter=sizes, index=1.39, power=power) for power in powers])
normalized = signals / powers[:, None]
np.testing.assert_allclose(normalized / normalized[0], 1, rtol=1e-10)

# %%
# A flat normalized response checks optical linearity upstream of the detector and ADC.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

for diameter, signal, ratio in zip(sizes, signals.T, normalized.T, strict=True):
    left.loglog(powers, signal, "o-", label=f"{diameter} nm")
    right.semilogx(powers, ratio, "o-")
left.legend(frameon=False)
left.set(title="Incident power sweep", xlabel="Laser power (mW)", ylabel="Scatter (pW)")
right.set(title="Response per milliwatt", xlabel="Laser power (mW)", ylabel="Scatter per mW (pW/mW)")

plt.show()
