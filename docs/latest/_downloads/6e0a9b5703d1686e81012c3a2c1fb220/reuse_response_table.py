"""
Reuse a sphere response table
=============================

Build and save a table, reload it for matching optics and compare with direct
scattering on independent particles.

The same event block is evaluated repeatedly. Timings cover coupling only and exclude
file I/O. Compare on your own hardware.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.fluidics import distributions
from FlowCyPy.response import OpticalResponseTable
from pathlib import Path
from tempfile import TemporaryDirectory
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

with TemporaryDirectory() as directory:
    path = Path(directory) / "response.npz"
    table.save(path=path)
    table = OpticalResponseTable.load(instrument=instrument, path=path)
direct_times = []
lookup_times = []
for iteration in range(5):
    start = perf_counter()
    optics.add_coupling_to_dataframe(event_collection=blocks)
    direct_times.append(perf_counter() - start)
    reference = blocks[0]["forward"].m_as("W").copy()
    start = perf_counter()
    table.apply(event_collection=blocks, optics=optics)
    lookup_times.append(perf_counter() - start)

frame = blocks[0]
diameter = frame["Diameter"].m_as("nm")
index = frame["RefractiveIndex"].m_as("RIU")
approximate = frame["forward"].m_as("W")
relative = 100 * abs(approximate / reference - 1)
cells = (np.searchsorted(size_grid, diameter) - 1, np.searchsorted(index_grid, index) - 1)
fallback = table.validate().max(axis=2)[cells] > 0.03
print("Direct fallback rows", int(fallback.sum()), "Maximum error (%)", relative.max())

# %%
# Estimate the break-even point for a repeated study.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

left.scatter(diameter, relative, s=8, alpha=0.5)
left.set(
    title="Accuracy against direct scattering",
    xlabel="Diameter (nm)",
    ylabel="Absolute relative error (%)",
)
right.plot(range(6), np.cumsum([0, *direct_times]), "o-", label="Direct")
right.plot(range(6), np.cumsum([build_time, *lookup_times]), "s-", label="Table + build")
right.set(title="Local elapsed time", xlabel="Batches of 1,000 particles", ylabel="Cumulative seconds")
right.legend(frameon=False)

plt.show()
