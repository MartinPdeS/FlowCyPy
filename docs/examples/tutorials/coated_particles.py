"""
Describe a particle with a core and shell
=========================================

Set core diameter, radial shell thickness and material indices. Match the outer
diameter to a homogeneous reference.

A 5 nm coating adds 10 nm to the core diameter. Hold the outside size fixed by
subtracting twice the shell thickness.
"""

from FlowCyPy.plotting import panels, COLORS as colors
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.fluidics import populations


def sphere_power(*, diameter, thickness, core_index=1.39, shell_index=1.46):
    """Return on-axis side-channel power in pW for outer diameters in nm.

    Parameters
    ----------
    diameter : array-like
        Outer diameter vector in nm.
    thickness : float or None
        Radial shell thickness in nm. None selects homogeneous spheres.
    core_index, shell_index : float
        Real material indices in a medium of index 1.33.
    """
    instrument = facs_canto()
    properties = dict(
        name="Sample", concentration=1e8 * ureg.particle / ureg.mL, medium_refractive_index=1.33
    )
    if thickness is None:
        particle = populations.SpherePopulation(
            **properties, diameter=100 * ureg.nm, refractive_index=core_index
        )
    else:
        particle = populations.CoreShellPopulation(
            **properties,
            core_diameter=90 * ureg.nm,
            shell_thickness=thickness * ureg.nm,
            core_refractive_index=core_index,
            shell_refractive_index=shell_index,
        )
    instrument.fluidics.scatterer_collection.add_population(particle)
    rate = instrument.fluidics.flow_cell.sample.volume_flow
    duration = len(diameter) * ureg.particle / (rate * particle.concentration)
    blocks = instrument.fluidics.generate_event_collection(
        run_time=duration, sampling_rate=10 * ureg.MHz, random_state=42
    )
    frame = blocks[0].dataframe
    for coordinate in ("x", "y"):
        frame.set_column(coordinate, np.zeros(len(diameter)), unit=ureg.m)
    if thickness is None:
        frame.set_column("Diameter", diameter * ureg.nm)
    else:
        frame.set_column("CoreDiameter", (diameter - 2 * thickness) * ureg.nm)
    instrument.opto_electronics.add_coupling_to_dataframe(event_collection=blocks)
    return frame["side"].m_as("pW")


sizes = np.linspace(60, 200, 71)
thickness = 5
uniform = sphere_power(diameter=sizes, thickness=None)
coated = sphere_power(diameter=sizes, thickness=thickness)

# %%
# Compute the outer diameter by hand and verify the equal-index case.

figure, (left, right) = panels(rows=1, columns=2)

for radius, color in [(50, colors[1]), (45, colors[0])]:
    left.shape(
        type="circle", x0=-radius, x1=radius, y0=-radius, y1=radius, fillcolor=color, line_width=0
    )
left.note(x=0, y=0, text="90 nm core", font_color="white")
left.note(x=33, y=34, text="5 nm shell", showarrow=True, ay=-40, ax=0)
left.axes(
    aspect="equal",
    xlim=(-65, 65),
    ylim=(-60, 70),
    xlabel="Position (nm)",
    ylabel="Position (nm)",
    title="100 nm outer diameter",
)
right.series(sizes, uniform, name="Uniform · 1.39")
right.series(sizes, coated, name="Shell · 1.46")
right.axes(
    yscale="log",
    xlabel="Outer diameter (nm)",
    ylabel="Collected power (pW)",
    title="Matched outer dimensions",
)

figure.show()
