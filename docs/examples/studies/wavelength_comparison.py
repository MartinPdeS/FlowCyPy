"""
Would a shorter wavelength help this assay?
===========================================

Compare 405 and 488 nm with identical angle, aperture, beam geometry and sample.
Specify equal power or equal photon flux.

Apply a simplified Poisson readout with 20% efficiency, 1 µs integration and 25 mean
background electrons. Use the same 99.9th percentile blank cutoff and 1,000 trials
per size. Material dispersion is excluded.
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

sizes = np.arange(30, 251, 3)
threshold = np.percentile(rng.poisson(background, 10000), 99.9)

# %%
# Isolate wavelength from collection geometry. Comparing two different factory channels
# changes both.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

for wavelength in [405, 488]:
    power = collected_power(diameter=sizes, index=1.39, wavelength=wavelength)
    energy = 6.626e-34 * 3e8 / (wavelength * 1e-9)
    samples = rng.poisson(
        (background + efficiency * power * 1e-18 / energy)[:, None], (sizes.size, 1000)
    )
    left.semilogy(sizes, power, label=f"{wavelength} nm")
    right.plot(sizes, 100 * np.mean(samples > threshold, axis=1))
left.set(title="20 mW at each wavelength", ylabel="Side scatter (pW)")
left.legend(frameon=False)
right.set(title=f"Above {threshold:.0f} photoelectrons", ylabel="Trials above threshold (%)")
for axis in [left, right]:
    axis.set_xlabel("Sphere diameter (nm)")

plt.show()
