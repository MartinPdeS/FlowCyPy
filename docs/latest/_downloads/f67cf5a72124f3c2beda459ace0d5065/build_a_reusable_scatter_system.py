"""
Define two scatter detectors
============================

Create detector channels with explicit collection angles, apertures and obscurations.
Keep the source and sample fixed.

The forward cone has a central obscuration. The colored sectors sketch the collection
apertures in air. Each median uses 40 beads.
"""

from FlowCyPy.plotting import panels, COLORS as colors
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

figure, (left, right) = panels(rows=1, columns=2)

left.note(x=0.05, y=0, text="Laser", showarrow=True, ay=0, ax=-85, arrowcolor=colors[2])
left.series(0, 0, mode="markers", color=colors[1], size=12.1)

for name, angle, color in [("FSC", 0, colors[0]), ("SSC", 90, colors[1])]:
    limits = [(-17, -6), (6, 17)] if name == "FSC" else [(49, 131)]

    for start, stop in limits:
        theta = np.deg2rad(np.linspace(start, stop, 60))
        left.series(
            np.r_[0, np.cos(theta)], np.r_[0, np.sin(theta)], color=color, opacity=0.35, fill="toself"
        )

    left.note(x=1.1 if angle == 0 else 0, y=1.1 if angle else 0, text=name)
    right.series(
        sizes,
        [np.median(block[name].m_as("pW")) for block in blocks],
        mode="lines+markers",
        name=name,
        symbol="circle",
    )

left.axes(title="Collection geometry · schematic", aspect="equal", xlim=(-1.2, 1.35), ylim=(-0.55, 1.35))
right.axes(title="Median power per bead", xlabel="Diameter (nm)", ylabel="Power (pW)", yscale="log")

figure.show()
