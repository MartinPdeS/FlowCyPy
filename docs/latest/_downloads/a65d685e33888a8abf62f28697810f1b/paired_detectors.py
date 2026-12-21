"""
Reuse one set of arrivals for several detectors
===============================================

Generate one event collection and evaluate matched channels on the same particles.
Retain row identity.

Compare optical powers at arrival with peak heights from the same acquisition.
Noise and triggering affect the measured peaks. Each recorded window contributes
one pair of heights, even when it contains several particles.
"""

from FlowCyPy.plotting import panels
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
forward = events["forward"].m_as("pW")
side = events["side"].m_as("pW")

# %%
# Check that paired points describe the same particle before comparing channels.

figure, (left, right) = panels(rows=1, columns=2)

left.series(forward, side, mode="markers", size=4.3, opacity=0.45)
left.axes(
    xlabel="Forward power (pW)",
    ylabel="Side power (pW)",
    title=f"Optical model · {len(forward)} arrivals",
)
record.plot_peaks(
    x="forward", y="side", panel=right, title=f"Acquisition · {record.number_of_triggers} windows"
)

figure.show()
