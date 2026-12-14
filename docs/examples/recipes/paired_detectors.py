"""
Reuse one set of arrivals for several detectors
===============================================

Generate one event collection and evaluate matched channels on the same particles.
Retain row identity.

Compare optical powers at arrival with peak heights from the same acquisition.
Noise and triggering affect the measured peaks. Each recorded window contributes
one pair of heights, even when it contains several particles.
"""

import matplotlib.pyplot as plt
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.fluidics import distributions


instrument = facs_canto(
    optical_power=200 * ureg.mW,
    threshold=0.4 * ureg.nV,
    background_power=0.1 * ureg.nW,
    include_rin_noise=True,
    include_shot_noise=True,
)

sizes = distributions.Normal(mean=100 * ureg.nm, standard_deviation=6 * ureg.nm, low_cutoff=60 * ureg.nm)
sample = microbeads(
    name="Beads", diameter=sizes, refractive_index=1.39, concentration=2e7 * ureg.particle / ureg.mL
)
instrument.fluidics.scatterer_collection.add_population(sample)
record = instrument.run(run_time=35 * ureg.ms, random_state=20)
events = record.event_collection[0]
peaks = record.peaks.get_flattened_dataframe()
forward = events["forward"].m_as("pW")
side = events["side"].m_as("pW")

# %%
# Check that paired points describe the same particle before comparing channels.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

left.scatter(forward, side, s=10, alpha=0.45)
left.set(
    xlabel="Forward power (pW)",
    ylabel="Side power (pW)",
    title=f"Optical model · {len(forward)} arrivals",
)
right.scatter(peaks["forward-H"], peaks["side-H"], color=colors[1], s=10, alpha=0.45)
right.set(
    xlabel="Forward height (counts)",
    ylabel="Side height (counts)",
    title=f"Acquisition · {len(peaks)} windows",
)
plt.show()
