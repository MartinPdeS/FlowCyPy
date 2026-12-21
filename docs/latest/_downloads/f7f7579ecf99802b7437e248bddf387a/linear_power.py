"""
Test power scaling in a linear model
====================================

Disable noise, hold particle position fixed and sweep source power before
digitization.

Hold the scattering geometry and material fixed. In this calculation optical power is
proportional to squared incident field. The tolerance only allows floating-point
discrepancies.
"""

from FlowCyPy.plotting import panels
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems import ScatterChannel, ScatterSystem
from FlowCyPy.response import sphere_power

powers = np.geomspace(1, 200, 9)
sizes = np.array([80, 120, 160])

channel = ScatterChannel(
    name="Scatter", phi_angle=90 * ureg.degree, numerical_aperture=0.65, sampling=400
)

system = ScatterSystem(wavelength=488 * ureg.nm, channels=(channel,))

signals = []

for power in powers:
    instrument = system(optical_power=power * ureg.mW)

    response = sphere_power(
        instrument=instrument, detector="Scatter", diameter=sizes * ureg.nm, refractive_index=1.39
    )
    signals.append(response.m_as("pW"))

signals = np.array(signals)
normalized = signals / powers[:, None]
np.testing.assert_allclose(normalized / normalized[0], 1, rtol=1e-10)

# %%
# A flat normalized response checks optical linearity upstream of the detector and ADC.

figure, (left, right) = panels(rows=1, columns=2)

for diameter, signal, ratio in zip(sizes, signals.T, normalized.T, strict=True):
    left.axes(xscale="log", yscale="log")
    left.series(powers, signal, mode="lines+markers", name=f"{diameter} nm", symbol="circle")
    right.axes(xscale="log")
    right.series(powers, ratio, mode="lines+markers", symbol="circle")

left.axes(title="Incident power sweep", xlabel="Laser power (mW)", ylabel="Scatter (pW)")
right.axes(
    title="Response per milliwatt", xlabel="Laser power (mW)", ylabel="Scatter per mW (pW/mW)"
)

figure.show()
