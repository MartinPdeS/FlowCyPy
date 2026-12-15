"""
Choose a timing tolerance from isolated beads
=============================================

Measure the delay from known arrivals to isolated maxima before matching a fresh
sample.

The shifted control counts any peak within tolerance after shifting by 37 µs,
ignoring window membership and uniqueness. It is a proximity diagnostic, not a false
discovery estimate.
"""

from FlowCyPy.plotting import panels
from FlowCyPy.plotting.distributions import histogram
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.digital_processing import DigitalProcessing, discriminator, peak_locator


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


run = acquire(density=2e7, duration=10)
processed = process(acquisition=run)
broad = processed.match_ground_truth(detector="forward", tolerance=2 * ureg.us)
isolated = broad.events.groupby("TriggerID").filter(lambda group: len(group) == 1)
errors = isolated.TimingError.dropna() * 1e6
tolerances = np.arange(0.05, 1.51, 0.05)
independent = process(acquisition=acquire(density=2e7, duration=10, seed=65))
peak_times = (
    independent.match_ground_truth(
        detector="forward", tolerance=2 * ureg.us
    ).peaks.TimeSeconds.to_numpy()
    * 1e6
)
arrival_times = independent.event_collection[0]["Time"].m_as("us")
shifted = (peak_times + 37) % 10000
nearest = np.min(abs(arrival_times[:, None] - shifted), axis=1)

# %%
# Choose a tolerance that accounts for electronics delay and limits accidental matches.

figure, (left, right) = panels(rows=1, columns=2)

left.add(histogram(values=errors, edges=np.histogram_bin_edges(errors, bins=20), showlegend=False))
left.axes(title="Isolated calibration matches", xlabel="Peak minus arrival (µs)", ylabel="Matches")
observed = [
    independent.match_ground_truth(detector="forward", tolerance=t * ureg.us).summary()["Recall"]
    for t in tolerances
]
right.series(tolerances, observed, name="One-to-one matches")
right.series(
    tolerances, [np.mean(nearest <= t) for t in tolerances], name="Shifted proximity", dash="dash"
)
right.axes(
    title="Independent test acquisition", xlabel="Allowed error (µs)", ylabel="Fraction of arrivals"
)

figure.show()
