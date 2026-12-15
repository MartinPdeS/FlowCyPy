"""
Can I distinguish more vesicles from brighter vesicles?
=======================================================

Can a smaller number of larger spheres produce a similar count to many dim spheres?
Compare two monodisperse samples under the same threshold.

Choose the concentration of the brighter sample by matching a pilot count. Compare
independent test data in nV so ADC auto-ranging cannot erase brightness differences.
"""

from FlowCyPy.plotting import panels
import numpy as np
import pandas as pd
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


# Calibrate the brighter sample concentration on a separate seed.
reference = process(acquisition=acquire(diameter=70, density=4e7, seed=12))
candidates = np.arange(1, 4.1, 0.5) * 1e7
rates = [
    process(acquisition=acquire(diameter=85, density=d, seed=12)).number_of_triggers for d in candidates
]
choice = candidates[np.argmin(abs(np.array(rates) - reference.number_of_triggers))]

# %%
# Test whether a count change alone identifies the cause. Report which extra measurement
# distinguishes the scenarios.

figure, (left, right) = panels(rows=1, columns=2)

distributions = {}
for size, density in [(70, 4e7), (85, choice)]:
    sample = acquire(diameter=size, density=density, seed=65)
    measured = process(acquisition=sample)
    digital = measured.signal.digital
    label = f"{size} nm · {density / 1e6:g} million/mL"
    print(label, measured.number_of_triggers, "windows in 5 ms")
    raw = sample.signal.analog["forward"].m_as("nV")
    indices = np.rint((digital.Time.to_numpy() * digital.attrs["units"]["Time"]).m_as("us") * 10).astype(
        int
    )
    maxima = pd.Series(raw[indices], index=digital.index).groupby(level="SegmentID").max()

    side = sample.signal.analog["side"].m_as("nV")
    side_maxima = pd.Series(side[indices], index=digital.index).groupby(level="SegmentID").max()
    left.series(
        maxima,
        side_maxima,
        mode="markers",
        name=f"{size} nm · {len(maxima)} windows",
        size=5.2,
        opacity=0.55,
    )
    distributions[label] = maxima
edges = np.histogram_bin_edges(np.concatenate(list(distributions.values())), bins=32)
for label, values in distributions.items():
    counts, edges = np.histogram(values, bins=edges)
    right.series(edges, np.r_[counts, counts[-1]], shape="hv", name=label)
left.axes(title="Similar counts in 5 ms", xlabel="Forward maximum (nV)", ylabel="Side maximum (nV)")
right.axes(title="Different peak distributions", xlabel="Forward maximum (nV)", ylabel="Windows")
figure.show()
