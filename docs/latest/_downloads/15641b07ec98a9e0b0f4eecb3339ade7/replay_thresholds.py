"""
Change the trigger without repeating the simulation
===================================================

Acquire once and reprocess the same waveform with two discriminators.

The voltage samples and noise realization stay fixed. Only the trigger setting
changes.
"""

from FlowCyPy.plotting import panels, COLORS as colors
import plotly.graph_objects as go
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


acquisition = acquire(diameter=75, density=1e8, duration=2)
signal = acquisition.signal.analog
time = signal["Time"].m_as("us")

# %%
# Read the two strips on the same time scale. A crossing can shift the start of a window
# as well as remove it.

figure, (left, right) = panels(rows=1, columns=2)

left.series(time[time < 120], signal["forward"].m_as("nV")[time < 120], color=colors[4], width=1)
for row, threshold in enumerate([0.33, 0.5]):
    result = process(acquisition=acquisition, threshold=threshold)
    digital = result.signal.digital
    intervals = digital.groupby(level="SegmentID").Time.agg(["min", "max"])
    start = (intervals["min"].to_numpy() * digital.attrs["units"]["Time"]).m_as("us")
    end = (intervals["max"].to_numpy() * digital.attrs["units"]["Time"]).m_as("us")
    left.reference(axis="y", start=threshold, color=colors[row], dash="dash", name=f"{threshold} nV")
    right.add(
        go.Bar(
            x=end - start,
            base=start,
            y=np.full(len(start), row),
            width=0.44,
            orientation="h",
            marker_color=colors[row],
            showlegend=False,
        )
    )
    print(threshold, len(start), "windows over 2 ms")
left.axes(xlabel="Time (µs)", ylabel="Signal (nV)", title="One acquisition", xlim=(0, 120))
right.axes(
    xlabel="Time (µs)",
    yticks=[0, 1],
    yticklabels=["0.33 nV", "0.50 nV"],
    title="Retained intervals",
    xlim=(0, 120),
    ylim=(-0.6, 1.6),
)

figure.show()
