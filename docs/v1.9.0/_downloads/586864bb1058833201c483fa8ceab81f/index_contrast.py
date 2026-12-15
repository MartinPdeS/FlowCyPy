"""
Specify particle and medium indices
===================================

Hold bead size fixed, then change the material and surrounding medium separately.
Track the refractive index contrast.

Use the same 90° detector and a 20 mW laser for each point. The dots mark equal
particle and medium indices.
"""

from FlowCyPy.plotting import panels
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


indices = np.linspace(1.30, 1.52, 111)
media = np.array([1.33, 1.38])
response = collected_power(diameter=120, index=indices, medium=media[:, None])

# %%
# Predict which sample is hardest to see and check the prediction against power.

figure, (axis,) = panels(rows=1, columns=1)

for medium, values in zip(media, response, strict=True):
    axis.series(indices, values, name=f"Medium {medium:.2f}")
    axis.series(medium, values[np.argmin(abs(indices - medium))], mode="markers", size=9.1)
axis.axes(
    xlabel="Particle refractive index", ylabel="Side scatter (pW)", title="120 nm spheres at 488 nm"
)

figure.show()
