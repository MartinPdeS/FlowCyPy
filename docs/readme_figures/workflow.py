"""Identify two bead populations from paired scatter heights."""

import FlowCyPy as fcp
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.units import ureg

concentration = 1e7 * ureg.particle / ureg.mL

small = fcp.distributions.Normal(mean=90 * ureg.nm, standard_deviation=4 * ureg.nm)
large = fcp.distributions.Normal(mean=110 * ureg.nm, standard_deviation=5 * ureg.nm)

beads_90 = microbeads(name="90 nm", diameter=small, refractive_index=1.39, concentration=concentration)
beads_110 = microbeads(name="110 nm", diameter=large, refractive_index=1.39, concentration=concentration)

sample = fcp.Sample(populations=[beads_90, beads_110])

instrument = fcp.systems.FACSCanto(
    optical_power=200 * ureg.mW,
    background_power=0.1 * ureg.nW,
    threshold=0.4 * ureg.nV,  # Trigger on forward scatter.
)

experiment = fcp.Experiment(sample=sample, cytometer=instrument)

result = experiment.run(duration=100 * ureg.ms, seed=42)

truth = result.ground_truth(detector="forward", tolerance=0.5 * ureg.us)

figure = truth.plot_peaks(
    x="forward",
    y="side",
    title="Can we distinguish 90 nm and 110 nm beads?",
    scatter_size=6,
    scatter_alpha=0.6,
    figure_size=(9, 5.5),
)

figure.show()
