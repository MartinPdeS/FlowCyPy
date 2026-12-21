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
from FlowCyPy.response import sphere_power

instrument = facs_canto()
sizes = np.linspace(60, 200, 71)
thickness = 5

uniform = sphere_power(
    instrument=instrument, detector="side", diameter=sizes * ureg.nm, refractive_index=1.39
).m_as("pW")

coated = sphere_power(
    instrument=instrument,
    detector="side",
    diameter=sizes * ureg.nm,
    refractive_index=1.39,
    shell_thickness=thickness * ureg.nm,
    shell_index=1.46,
).m_as("pW")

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
