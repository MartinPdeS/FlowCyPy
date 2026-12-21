"""
Can a homogeneous sphere represent a membrane-bound particle?
=============================================================

Match outer diameter and medium for homogeneous and core-shell spheres. Sweep shell
thickness across a range of outer diameters.

Compare on-axis power with a homogeneous sphere of index 1.39. Replace near-zero
denominators below 10⁻⁹ pW with missing values and check equal-index agreement.
"""

from FlowCyPy.plotting import panels
import plotly.graph_objects as go
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.response import sphere_power

instrument = facs_canto()
sizes = np.linspace(50, 250, 51)
thicknesses = [1, 2, 3, 4, 5, 6, 7, 8]

baseline = sphere_power(
    instrument=instrument, detector="side", diameter=sizes * ureg.nm, refractive_index=1.39
).m_as("pW")

control = sphere_power(
    instrument=instrument,
    detector="side",
    diameter=sizes * ureg.nm,
    refractive_index=1.39,
    shell_thickness=5 * ureg.nm,
    shell_index=1.39,
).m_as("pW")
np.testing.assert_allclose(baseline, control, rtol=1e-8)
powers = sphere_power(
    instrument=instrument,
    detector="side",
    diameter=sizes * ureg.nm,
    refractive_index=1.39,
    shell_thickness=np.array(thicknesses)[:, None] * ureg.nm,
    shell_index=1.46,
).m_as("pW")

relative = 100 * (powers - baseline) / np.where(baseline > 1e-9, baseline, np.nan)

# %%
# Decide whether a simpler optical model meets a stated error tolerance.

figure, (left, right) = panels(rows=1, columns=2)

grid = left.add(
    go.Heatmap(x=sizes, y=thicknesses, z=np.asarray(relative), colorscale="viridis", showscale=True)
)
grid.update(colorbar_title="Power change (%)")
left.axes(title="Shell index 1.46", xlabel="Outer diameter (nm)", ylabel="Shell thickness (nm)")

for row in [0, 3, 7]:
    right.series(sizes, relative[row], name=f"{thicknesses[row]} nm")

right.axes(
    title="Change from homogeneous sphere",
    xlabel="Outer diameter (nm)",
    ylabel="Relative power change (%)",
)

figure.show()
