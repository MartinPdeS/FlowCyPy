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


sizes = np.linspace(50, 250, 51)
thicknesses = [1, 2, 3, 4, 5, 6, 7, 8]
baseline = sphere_power(diameter=sizes, thickness=None)
control = sphere_power(diameter=sizes, thickness=5, shell_index=1.39)
np.testing.assert_allclose(baseline, control, rtol=1e-8)
powers = np.array([sphere_power(diameter=sizes, thickness=value) for value in thicknesses])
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
