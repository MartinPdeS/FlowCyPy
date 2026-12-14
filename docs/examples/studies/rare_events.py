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

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.digital_processing import DigitalProcessing, discriminator, peak_locator


def sample_events(*, population, duration=5, seed=42):
    """Draw one event block for a population over duration in ms using the supplied seed."""
    instrument = facs_canto()
    instrument.fluidics.scatterer_collection.add_population(population)
    events = instrument.fluidics.generate_event_collection(
        run_time=duration * ureg.ms, sampling_rate=10 * ureg.MHz, random_state=seed
    )
    return events[0]


# Estimate single-particle recovery in a sparse reference acquisition.


def acquire(
    *, diameter=100, index=1.39, density=1e7, duration=5, seed=42, power=200, background=0.1, noise=True
):
    """Simulate a raw waveform for identical spheres.

    Parameters
    ----------
    diameter, index, density : float
        Diameter in nm, particle index and concentration in particles/mL.
    duration, seed : int
        Duration in ms and random seed.
    power, background : float
        Laser power in mW and background in nW.
    noise : bool
        Include shot noise.

    Returns
    -------
    RunRecord
        Unfiltered acquisition with the laser intensity noise disabled.
    """
    instrument = facs_canto(
        optical_power=power * ureg.mW,
        background_power=background * ureg.nW,
        include_rin_noise=False,
        include_shot_noise=noise,
    )
    instrument.opto_electronics.analog_processing = []
    sample = microbeads(
        name="Beads",
        diameter=diameter * ureg.nm,
        refractive_index=index,
        concentration=density * ureg.particle / ureg.mL,
    )
    instrument.fluidics.scatterer_collection.add_population(sample)
    return instrument.acquire(run_time=duration * ureg.ms, random_state=seed)


def process(*, acquisition, threshold=0.351, post=60):
    """Trigger on forward voltage and report one maximum per channel.

    Parameters
    ----------
    acquisition : RunRecord
        Raw signal sampled at 10 MHz.
    threshold, post : float, int
        Absolute threshold in nV and samples after crossing.

    Returns
    -------
    RunRecord
        Processed acquisition including digital segments.
    """
    trigger = discriminator.FixedWindow(
        trigger_channel="forward",
        threshold=threshold * ureg.nV,
        pre_buffer=5,
        post_buffer=post,
        max_triggers=-1,
    )
    locator = peak_locator.GlobalPeakLocator(compute_width=False)
    processing = DigitalProcessing(discriminator=trigger, peak_locator=locator)
    return acquisition.process(digital_processing=processing)


sample = acquire(diameter=85, density=1e7, duration=20)
result = process(acquisition=sample)
probability = result.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us).summary()["Recall"]
generator = np.random.default_rng(42)
volumes = np.geomspace(0.1, 10, 40)
mean_targets = 5 * volumes
arrivals = generator.poisson(mean_targets, size=(3000, len(volumes)))
matches = generator.binomial(arrivals, probability)
false_events = generator.poisson(0.1 * volumes, size=matches.shape)

# %%
# Plan acquisition volume. FlowCyPy rounds explicit population counts, so sample
# abundances externally if modeling counting fluctuations.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

for minimum in (1, 5, 10):
    left.plot(volumes, 100 * (matches >= minimum).mean(axis=0), label=f"At least {minimum}")
left.set(
    title=f"Reference recovery · {probability:.0%}", ylabel="Runs reaching target (%)", xscale="log"
)
left.legend(frameon=False)
right.plot(volumes, matches.mean(axis=0), label="Matched targets")
right.plot(volumes, false_events.mean(axis=0), label="False positives", ls="--")
right.set(title="Illustrative gate contamination", ylabel="Mean count per run")
right.legend(frameon=False)
for panel in (left, right):
    panel.set_xlabel("Sample volume (µL)")

plt.show()
