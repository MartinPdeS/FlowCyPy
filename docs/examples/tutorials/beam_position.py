"""
Place a laser at the interrogation point
========================================

Configure a Gaussian beam. Evaluate illumination for particles at several transverse
positions and compare speeds on the central trajectory.

A particle moving at 6 m/s covers 6 µm per microsecond. The curves describe
illumination before scattering and amplification.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto


beam = facs_canto().opto_electronics.source
offsets = [60, 30, 0]
positions = np.linspace(-24, 24, 201)
time = np.linspace(-4, 4, 201)

# %%
# Find which change affects peak height and which affects transit time.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

for offset in offsets:
    field = beam.get_amplitude_signal(
        x=np.zeros_like(positions) * ureg.um,
        y=np.full_like(positions, offset) * ureg.um,
        z=positions * ureg.um,
    )
    intensity = field.m_as("V/m") ** 2
    left.plot(positions, intensity / 1e6, label=f"{offset} µm")
for speed in (3, 6, 9):
    right.plot(
        time, np.interp(time * speed, positions, intensity, left=0, right=0) / 1e6, label=f"{speed} m/s"
    )
right.legend(frameon=False)
left.set(title="Beam cross-sections", xlabel="Axial position (µm)", ylabel="Squared field (kV²/m²)")
left.legend(title="Lateral offset", frameon=False)
right.set(
    title="Centered trajectories", xlabel="Time from crossing (µs)", ylabel="Squared field (kV²/m²)"
)

plt.show()
