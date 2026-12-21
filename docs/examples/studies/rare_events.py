"""
How long must I acquire to see a rare population?
=================================================

Estimate recovery from a FlowCyPy bead run, then propagate random rare-particle
counts outside the simulator. The false-positive rate here is an assumption to
replace with a negative control.

A planning model uses 3,000 Poisson draws per volume at five targets/µL and an
assumed independent background of 0.1 positives/µL. It assumes constant recovery and
ignores coincidence.
"""

from FlowCyPy.plotting import panels
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.digital_processing import DigitalProcessing, discriminator, peak_locator
# Estimate single-particle recovery in a sparse reference acquisition.

instrument = facs_canto(
    optical_power=200 * ureg.mW,
    background_power=0.1 * ureg.nW,
    include_rin_noise=False,
    include_shot_noise=True,
)

instrument.opto_electronics.analog_processing = []  # Bypass the preset analog filters.

beads = microbeads(
    name="Beads",
    diameter=85 * ureg.nm,
    refractive_index=1.39,
    concentration=1e7 * ureg.particle / ureg.mL,
)
instrument.fluidics.scatterer_collection.add_population(beads)

sample = instrument.acquire(run_time=20 * ureg.ms, random_state=42)

trigger = discriminator.FixedWindow(
    trigger_channel="forward",
    threshold=0.351 * ureg.nV,
    pre_buffer=5,
    post_buffer=60,
    max_triggers=-1,  # Record every trigger.
)

global_locator = peak_locator.GlobalPeakLocator(compute_width=False)

processing = DigitalProcessing(discriminator=trigger, peak_locator=global_locator)

result = sample.process(digital_processing=processing)

probability = result.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us).summary()[
    "Recall"
]

generator = np.random.default_rng(42)
volumes = np.geomspace(0.1, 10, 40)
mean_targets = 5 * volumes
arrivals = generator.poisson(mean_targets, size=(3000, len(volumes)))
matches = generator.binomial(arrivals, probability)
false_events = generator.poisson(0.1 * volumes, size=matches.shape)

# %%
# Plan acquisition volume. FlowCyPy rounds explicit population counts, so sample
# abundances externally if modeling counting fluctuations.

figure, (left, right) = panels(rows=1, columns=2)

for minimum in (1, 5, 10):
    left.series(volumes, 100 * (matches >= minimum).mean(axis=0), name=f"At least {minimum}")

left.axes(
    title=f"Reference recovery · {probability:.0%}", ylabel="Runs reaching target (%)", xscale="log"
)
right.series(volumes, matches.mean(axis=0), name="Matched targets")
right.series(volumes, false_events.mean(axis=0), name="False positives", dash="dash")
right.axes(title="Illustrative gate contamination", ylabel="Mean count per run")

for panel in (left, right):
    panel.axes(xlabel="Sample volume (µL)")

figure.show()
