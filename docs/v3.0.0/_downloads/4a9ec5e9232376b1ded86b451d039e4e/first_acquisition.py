"""
From a bead mixture to a scatter plot
=====================================

Can you identify a bead from its forward and side scatter signals?
First look at the recorded peaks alone. Then reveal the simulated bead
identities to see where the two sizes overlap.
"""

import FlowCyPy as fcp
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.units import ureg

# %%
# Mix two bead sizes
# ------------------
# Give both populations the same refractive index and concentration.
# The standard deviations describe the spread of diameters within each group.

concentration = 1e7 * ureg.particle / ureg.mL
small = fcp.distributions.Normal(mean=90 * ureg.nm, standard_deviation=4 * ureg.nm)
large = fcp.distributions.Normal(mean=110 * ureg.nm, standard_deviation=5 * ureg.nm)

beads_90 = microbeads(
    name="90 nm",
    diameter=small,
    refractive_index=1.39,
    concentration=concentration,
)

beads_110 = microbeads(
    name="110 nm",
    diameter=large,
    refractive_index=1.39,
    concentration=concentration,
)

sample = fcp.Sample(populations=[beads_90, beads_110])

# %%
# Record a short acquisition
# --------------------------
# The FACSCanto preset includes shot noise and laser intensity noise.
# The trigger threshold is illustrative. For a quantitative study, set
# it using a blank acquisition.

instrument = fcp.systems.FACSCanto(
    optical_power=200 * ureg.mW,
    background_power=0.1 * ureg.nW,
    threshold=0.4 * ureg.nV,
)

experiment = fcp.Experiment(sample=sample, cytometer=instrument)

result = experiment.run(duration=35 * ureg.ms, seed=42)

print("Particle arrivals", result.record.number_of_scatterers)
print("Trigger windows", result.record.number_of_triggers)

# %%
# Inspect the recorded peaks
# --------------------------
# Each point pairs the forward and side maxima of one trigger window.
# Look for two peaks in the histogram above the scatter plot.

result.plot.peaks(x="forward", y="side").show()

# %%
# Reveal the particle identities
# ------------------------------
# A label requires a single arrival in the window and a forward peak
# within 0.5 µs of that arrival. Unassigned points remain gray.
# Compare the overlap along the two axes before choosing a detector.

truth = result.ground_truth(detector="forward", tolerance=0.5 * ureg.us)
truth.plot_peaks(x="forward", y="side", color="Population").show()
