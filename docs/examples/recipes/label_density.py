"""
Compare surface and volume labeling
===================================

Set equal expected labels at one reference diameter. Vary diameter while holding the
two densities fixed.


"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.fluidics import distributions
from FlowCyPy.fluorescence import Label
from FlowCyPy.dyes import fitc


reference = 200 * ureg.nm
labels = [
    Label(fluorophore=fitc(), molecules_per_area=1000 / (np.pi * reference**2)),
    Label(fluorophore=fitc(), molecules_per_volume=6000 / (np.pi * reference**3)),
]
sizes = distributions.Uniform(lower_bound=100 * ureg.nm, upper_bound=350 * ureg.nm)

# %%
# Identify which loading assumption better represents the intended sample.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

for axis, label, exponent, title in zip((left, right), labels, [2, 3], ["Surface", "Volume"]):
    instrument = facs_canto()
    sample = microbeads(
        name=title,
        diameter=sizes,
        refractive_index=1.5,
        concentration=1e9 * ureg.particle / ureg.mL,
        labels=[label],
    )
    instrument.fluidics.scatterer_collection.add_population(sample)
    block = instrument.fluidics.generate_event_collection(
        run_time=1 * ureg.ms, sampling_rate=1 * ureg.MHz, random_state=23
    )[0]
    diameter = block.get_quantity("Diameter").m_as("nm")
    count = block.get_quantity(label.column_name).m_as("")
    axis.scatter(diameter, count, s=5, alpha=0.25)
    grid = np.arange(100, 351)
    axis.plot(
        grid, 1000 * (grid / 200) ** exponent, color=colors[1], label=f"Expected ∝ diameter^{exponent}"
    )
    axis.set(title=title, xlabel="Diameter (nm)", ylabel="Labels per bead", ylim=(0, 5700))
    axis.legend(frameon=False)

plt.show()
