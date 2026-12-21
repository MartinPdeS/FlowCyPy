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
from FlowCyPy.response import sphere_power

indices = np.linspace(1.30, 1.52, 111)
media = np.array([1.33, 1.38])

channel = ScatterChannel(
    name="Scatter", phi_angle=90 * ureg.degree, numerical_aperture=0.65, sampling=400
)

system = ScatterSystem(wavelength=488 * ureg.nm, channels=(channel,))

instrument = system(optical_power=20 * ureg.mW)

response = sphere_power(
    instrument=instrument,
    detector="Scatter",
    diameter=120 * ureg.nm,
    refractive_index=indices,
    medium=media[:, None],
).m_as("pW")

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
