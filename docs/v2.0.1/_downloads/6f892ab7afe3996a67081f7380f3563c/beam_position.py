"""
Place a laser at the interrogation point
========================================

Configure a Gaussian beam. Evaluate illumination for particles at several transverse
positions and compare speeds on the central trajectory.

A particle moving at 6 m/s covers 6 µm per microsecond. The curves describe
illumination before scattering and amplification.
"""

from FlowCyPy.plotting import panels
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto


beam = facs_canto().opto_electronics.source
offsets = [60, 30, 0]
positions = np.linspace(-24, 24, 201)
time = np.linspace(-4, 4, 201)

# %%
# Find which change affects peak height and which affects transit time.

figure, (left, right) = panels(rows=1, columns=2)

for offset in offsets:
    field = beam.get_amplitude_signal(
        x=np.zeros_like(positions) * ureg.um,
        y=np.full_like(positions, offset) * ureg.um,
        z=positions * ureg.um,
    )

    intensity = field.m_as("V/m") ** 2
    left.series(positions, intensity / 1000000.0, name=f"{offset} µm")

for speed in (3, 6, 9):
    right.series(
        time,
        np.interp(time * speed, positions, intensity, left=0, right=0) / 1000000.0,
        name=f"{speed} m/s",
    )

left.axes(title="Beam cross-sections", xlabel="Axial position (µm)", ylabel="Squared field (kV²/m²)")
right.axes(
    title="Centered trajectories", xlabel="Time from crossing (µs)", ylabel="Squared field (kV²/m²)"
)

figure.show()
