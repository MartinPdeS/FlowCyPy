"""
Verify a homogeneous core-shell limit
=====================================

Set the core and shell indices equal and compare with a homogeneous sphere of the
same outer diameter.

Test a radial shell thickness of 5 nm in the preset side channel. The relative
tolerance allows solver roundoff with an absolute floor of 10⁻¹² pW near zero.
"""

from FlowCyPy.plotting import panels
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.response import sphere_power

instrument = facs_canto()
sizes = np.linspace(50, 350, 120)

homogeneous = sphere_power(
    instrument=instrument, detector="side", diameter=sizes * ureg.nm, refractive_index=1.39
).m_as("pW")

coated = sphere_power(
    instrument=instrument,
    detector="side",
    diameter=sizes * ureg.nm,
    refractive_index=1.39,
    shell_thickness=5 * ureg.nm,
    shell_index=1.39,
).m_as("pW")
np.testing.assert_allclose(coated, homogeneous, rtol=1e-8, atol=1e-12)

# %%
# Use the known limiting case to catch geometry or material mapping errors.

figure, (left, right) = panels(rows=1, columns=2)

left.series(sizes, homogeneous, name="Sphere")
left.series(sizes, coated, name="Equal-index shell", dash="dash")
left.axes(yscale="log", title="Matched outer diameter", xlabel="Diameter (nm)", ylabel="Power (pW)")
right.series(sizes, (coated - homogeneous) / homogeneous, width=1)
right.axes(title="Numerical residual", xlabel="Diameter (nm)", ylabel="Relative power difference")

figure.show()
