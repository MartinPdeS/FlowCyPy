"""
Set a trigger from a blank
==========================

Acquire a zero-concentration sample with background and noise enabled. Apply its
threshold to a bead acquisition.

Set a voltage threshold four standard deviations above the blank median. Both test
acquisitions last 5 ms. An arrival in a window does not guarantee a resolved peak.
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


blank = acquire(density=0, seed=12)
control = blank.signal.analog["forward"].m_as("nV")
threshold = np.median(control) + 4 * np.std(control)
validation = acquire(density=0, seed=25)
sample = acquire(diameter=75, seed=44)

# %%
# Identify an empty window and explain why it is different from a missed bead.

figure, (left, right) = panels(rows=1, columns=2)

figure.update_layout(barmode="stack")
for acquisition, label in [(validation, "Blank"), (sample, "75 nm beads")]:
    signal = acquisition.signal.analog["forward"].m_as("nV")
    counts, edges = np.histogram(signal, bins=np.linspace(0, 1, 100))
    left.series(edges, np.r_[counts, counts[-1]], shape="hv", name=label)
    result = process(acquisition=acquisition, threshold=threshold)
    occupancy = result.coincidence_statistics()
    empty = occupancy["EmptySegments"]
    right.add(
        go.Bar(
            x=[label],
            y=[empty],
            name="Empty",
            legendgroup="Empty",
            showlegend=label == "Blank",
            marker_color=colors[1],
        )
    )
    right.add(
        go.Bar(
            x=[label],
            y=[occupancy["TriggerSegments"]],
            name="Occupied",
            legendgroup="Occupied",
            showlegend=label == "Blank",
            marker_color=colors[0],
        )
    )
left.reference(axis="x", start=threshold, color=colors[2], dash="dash", name=f"{threshold:.2f} nV")
left.axes(
    yscale="log",
    xlabel="Forward voltage (nV)",
    ylabel="Samples per bin",
    title="Threshold from an independent blank",
)
right.axes(ylabel="Windows in 5 ms", title="Did an arrival fall inside?")

figure.show()
