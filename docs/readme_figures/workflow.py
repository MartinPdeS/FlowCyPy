"""Identify two bead populations from paired scatter heights."""

from FlowCyPy.fluidics.distributions import Normal
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.units import ureg

instrument = facs_canto(
    optical_power=200 * ureg.mW,
    background_power=0.1 * ureg.nW,
    threshold=0.4 * ureg.nV,
    include_shot_noise=True,
    include_rin_noise=True,
)
density = 1e7 * ureg.particle / ureg.mL
small = Normal(mean=90 * ureg.nm, standard_deviation=4 * ureg.nm)
large = Normal(mean=110 * ureg.nm, standard_deviation=5 * ureg.nm)
beads_90 = microbeads(name="90 nm", diameter=small, refractive_index=1.39, concentration=density)
beads_110 = microbeads(name="110 nm", diameter=large, refractive_index=1.39, concentration=density)
instrument.fluidics.scatterer_collection.add_population(beads_90, beads_110)

record = instrument.run(run_time=100 * ureg.ms, random_state=42)
truth = record.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
figure = truth.plot_peaks(
    x="forward",
    y="side",
    title="Can we distinguish 90 nm and 110 nm beads?",
    scatter_size=6,
    scatter_alpha=0.6,
    figure_size=(9, 5.5),
)
figure.show()
