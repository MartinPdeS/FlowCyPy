"""
Define two scatter detectors
============================

Create detector channels with explicit collection angles, apertures and obscurations.
Keep the source and sample fixed.

The forward cone has a central obscuration. The colored sectors sketch the collection
apertures in air. Each median uses 40 beads.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems import ScatterChannel, ScatterSystem
from FlowCyPy.samples.beads import microbeads


side = ScatterChannel(name="SSC", phi_angle=90 * ureg.degree, numerical_aperture=0.65, sampling=500)
forward = ScatterChannel(
    name="FSC",
    phi_angle=0 * ureg.degree,
    numerical_aperture=0.3,
    cache_numerical_aperture=0.1,
    sampling=500,
)
system = ScatterSystem(wavelength=488 * ureg.nm, channels=(side, forward))
instrument = system(optical_power=20 * ureg.mW)
sizes = [80, 120, 180, 240]
for size in sizes:
    beads = microbeads(
        name=f"{size} nm",
        diameter=size * ureg.nm,
        refractive_index=1.45,
        concentration=2e7 * ureg.particle / ureg.mL,
    )
    instrument.fluidics.scatterer_collection.add_population(beads)
blocks = instrument.acquire(run_time=2 * ureg.ms, random_state=42).event_collection

# %%
# Explain which optical settings the detector names alone leave unspecified.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

left.annotate(
    "", xy=(0.05, 0), xytext=(-1, 0), arrowprops={"arrowstyle": "->", "color": colors[2], "lw": 3}
)
left.scatter(0, 0, s=80, c=colors[1])
for name, angle, color in [("FSC", 0, colors[0]), ("SSC", 90, colors[1])]:
    limits = [(-17, -6), (6, 17)] if name == "FSC" else [(49, 131)]
    for start, stop in limits:
        theta = np.deg2rad(np.linspace(start, stop, 60))
        left.fill(np.r_[0, np.cos(theta)], np.r_[0, np.sin(theta)], color=color, alpha=0.35)
    left.text(1.1 if angle == 0 else 0, 1.1 if angle else 0, name, ha="center")
    right.plot(sizes, [np.median(block[name].m_as("pW")) for block in blocks], "o-", label=name)
left.set(title="Collection geometry · schematic", aspect="equal", xlim=(-1.2, 1.35), ylim=(-0.55, 1.35))
left.axis("off")
right.set(title="Median power per bead", xlabel="Diameter (nm)", ylabel="Power (pW)", yscale="log")
right.legend(frameon=False)

plt.show()
