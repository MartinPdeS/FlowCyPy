"""
Check interpolation between response-table nodes
================================================

Compare direct calculations with predictions at independent off-grid diameters and
indices, including rapidly changing regions.

The midpoint acceptance tolerance is 3%. Independent points probe other positions
within each cell. The table switches to direct calculations for rejected cells.
"""

from FlowCyPy.plotting import panels, COLORS as colors
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.fluidics import distributions
from FlowCyPy.response import OpticalResponseTable
from time import perf_counter


instrument = facs_canto()
size_grid = np.linspace(70, 170, 41)
index_grid = np.linspace(1.37, 1.49, 13)
start = perf_counter()

table = OpticalResponseTable(
    instrument=instrument, diameter=size_grid * ureg.nm, refractive_index=index_grid, rtol=0.03
).build()

build_time = perf_counter() - start
distribution = distributions.Uniform(lower_bound=71 * ureg.nm, upper_bound=169 * ureg.nm)
indices = distributions.Uniform(lower_bound=1.371 * ureg.RIU, upper_bound=1.489 * ureg.RIU)

beads = microbeads(
    name="Test",
    diameter=distribution,
    refractive_index=indices,
    concentration=2e8 * ureg.particle / ureg.mL,
)
instrument.fluidics.scatterer_collection.add_population(beads)
blocks = instrument.fluidics.generate_event_collection(
    run_time=5 * ureg.ms, sampling_rate=10 * ureg.MHz, random_state=31
)

optics = instrument.opto_electronics

optics.add_coupling_to_dataframe(event_collection=blocks)
reference = blocks[0]["forward"].m_as("W").copy()
table.apply(event_collection=blocks, optics=optics)

frame = blocks[0]
diameter = frame["Diameter"].m_as("nm")
index = frame["RefractiveIndex"].m_as("RIU")
approximate = frame["forward"].m_as("W")
relative = 100 * abs(approximate / reference - 1)
cells = (np.searchsorted(size_grid, diameter) - 1, np.searchsorted(index_grid, index) - 1)
fallback = table.validate().max(axis=2)[cells] > 0.03

print("Direct fallback rows", int(fallback.sum()), "Maximum error (%)", relative.max())

# %%
# Test whether midpoint checks miss larger errors elsewhere in a cell.

figure, (left, right) = panels(rows=1, columns=2)

points = left.series(diameter, index, mode="markers", color=relative, size=4.9, colorscale="viridis")
points.update(marker_colorbar_title="Absolute relative error (%)")
left.axes(title="Independent particle properties", xlabel="Diameter (nm)", ylabel="Refractive index")
ordered = np.sort(relative[~fallback])
right.series(
    ordered,
    np.arange(len(ordered), 0, -1) / len(ordered),
)
right.reference(axis="x", start=3, color=colors[1], dash="dash", name="Midpoint tolerance")
right.axes(
    yscale="log",
    title="Interpolated particles only",
    xlabel="Absolute relative error (%)",
    ylabel="Fraction at or above error",
)

figure.show()
