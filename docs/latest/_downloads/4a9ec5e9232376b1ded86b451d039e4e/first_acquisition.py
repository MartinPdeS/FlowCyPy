"""
From a bead mixture to a scatter plot
=====================================

Can two bead sizes be distinguished in a single measurement? Run a simulated
sample and compare what the detector records with the known bead identities.

The diameters are nominal. Use an illustrative 4.5% diameter CV with a lower
cutoff at 80% of the mean. Enable shot noise and relative intensity noise.
"""

from FlowCyPy.samples.beads import microbeads
from FlowCyPy.fluidics import distributions
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.units import ureg

# %%
# Start with a preset and two bead sizes
# --------------------------------------
# Give both populations the same material and concentration. The absolute
# trigger is illustrative. Use a blank to set it for a quantitative study.
instrument = facs_canto(
    optical_power=200 * ureg.mW,
    threshold=0.4 * ureg.nV,
    background_power=0.1 * ureg.nW,
    include_rin_noise=True,
    include_shot_noise=True,
)

small_beads_diameter = distributions.Normal(
    mean=90 * ureg.nm,
    standard_deviation=90 * 0.045 * ureg.nm,
    low_cutoff=90 * 0.8 * ureg.nm,
)
small_beads = microbeads(
    name="90 nm",
    diameter=small_beads_diameter,
    refractive_index=1.39,
    concentration=1e7 * ureg.particle / ureg.mL,
)

large_beads_diameter = distributions.Normal(
    mean=110 * ureg.nm,
    standard_deviation=110 * 0.045 * ureg.nm,
    low_cutoff=110 * 0.8 * ureg.nm,
)
large_beads = microbeads(
    name="110 nm",
    diameter=large_beads_diameter,
    refractive_index=1.39,
    concentration=1e7 * ureg.particle / ureg.mL,
)

instrument.fluidics.scatterer_collection.add_population(small_beads, large_beads)
record = instrument.run(run_time=35 * ureg.ms, random_state=42)
print("Arrivals", record.number_of_scatterers)
print("Trigger windows", record.number_of_triggers)

# %%
# Plot the detected heights
# -------------------------
# Each point pairs the forward and side maxima of one recorded window.
# The marginal histograms show the distribution in each detector.

record.plot_peaks(x="forward", y="side").show()

# %%
# Check the populations
# ---------------------
# Use the same peaks and identify the particles that generated them.
# A label requires a single arrival in the window and a forward peak within
# 0.5 µs of that arrival. The remaining windows appear as Unassigned.

truth = record.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
truth.plot_peaks(x="forward", y="side", color="Population").show()
