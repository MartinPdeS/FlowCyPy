"""
Can bright particles trigger too early to be measured?
======================================================

Replay identical acquisitions with short and long post-trigger windows and the same
pre-trigger buffer.

Points are means across three 5 ms runs. Bands span the three runs, not confidence
intervals. The laser is set to 200 mW and analog filters are bypassed. Horizontal
bars mark actual saved samples. A valid match requires the center inside the window.
A longer window can increase coincidence.
"""

from FlowCyPy.plotting import panels, COLORS as colors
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


# %%
# Freeze one voltage threshold before comparing samples
# ------------------------------------------------------
# A separate 10 ms blank sets the baseline and noise scale. Keep that
# calibration fixed across all settings and independent test seeds.
blank = acquire(density=0, seed=10, duration=10)
voltage = blank.signal.analog["forward"].m_as("nV")
baseline = np.median(voltage)
noise_scale = np.std(voltage)
threshold = baseline + 5 * noise_scale
print(f"Threshold {threshold:.3f} nV")


def trace(*, axis, x, values, label, marker="o"):
    """Draw the mean and full range of replicate rows at each x value."""
    values = np.asarray(values)
    line = axis.series(
        x,
        values.mean(axis=0),
        mode="lines+markers",
        name=label,
        symbol={"o": "circle", "s": "square", "^": "triangle-up", "x": "x"}[marker],
        width=2,
    )
    axis.band(x, values.min(axis=0), values.max(axis=0), color=line.line.color, opacity=0.16)


def recovery(*, result):
    """Return percent of arrivals matched one-to-one within 0.5 µs in their window."""
    truth = result.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
    return 100 * truth.summary()["Recall"]


sizes = np.arange(80, 201, 20)
fractions = {16: [], 60: []}
for seed in range(41, 44):
    runs = [acquire(diameter=size, seed=seed) for size in sizes]
    for post in fractions:
        fractions[post].append(
            [recovery(result=process(acquisition=run, threshold=threshold, post=post)) for run in runs]
        )

# %%
# Inspect the first isolated bead in one of the bright acquisitions.
run = runs[list(sizes).index(160)]
times = run.signal.analog["Time"].m_as("us")
centers = run.event_collection[0]["Time"].m_as("us")
center = next(t for t in centers if 8 < t < 4990 and np.count_nonzero(abs(centers - t) < 10) == 1)
selected = abs(times - center) < 5

# %%
# A bright bead crosses the same absolute threshold earlier. Compare each window end
# against time zero before interpreting the match rate.

figure, (left, right) = panels(rows=1, columns=2)

signal = run.signal.analog["forward"].m_as("nV")[selected]
left.series(times[selected] - center, signal, color="#223853")
left.reference(axis="x", start=0, color=colors[4], dash="dot")
for row, (post, values) in enumerate(fractions.items()):
    windows = process(acquisition=run, threshold=threshold, post=post).signal.digital
    offsets = (windows["Time"].to_numpy() * windows.attrs["units"]["Time"]).m_as("us") - center
    near = offsets[abs(offsets) < 7]
    for position in np.atleast_1d(signal.max() * (1.17 + 0.16 * row)):
        left.shape(
            type="line",
            x0=near.min(),
            x1=near.max(),
            y0=position,
            y1=position,
            line_color=colors[row],
            line_width=6,
        )
    trace(
        axis=right,
        x=sizes,
        values=values,
        label=f"{post / 10:g} µs after crossing",
        marker=["o", "s"][row],
    )
left.axes(
    title="Stored intervals · 160 nm bead",
    xlabel="Time from arrival (µs)",
    ylabel="Forward signal (nV)",
    ylim=(0, 1.45 * signal.max()),
)
right.axes(
    title="Timing matches across bead sizes",
    xlabel="Sphere diameter (nm)",
    ylabel="Matched arrivals (%)",
    ylim=(-3, 104),
)

figure.show()
