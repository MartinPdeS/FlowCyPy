"""
How much recovery does a quieter blank cost?
============================================

Calibrate on one blank. Replay held-out blank and dim sample waveforms over the same
absolute thresholds.

Points are means across three 5 ms runs. Bands span the three runs, not confidence
intervals. The laser is set to 200 mW and analog filters are bypassed. The left scale
is linear to 100/s, then logarithmic. At low thresholds, chance timing matches can
inflate recovery.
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


multipliers = np.arange(2.5, 8.1, 0.5)
false_rates = []
recalls = []
for seed in range(41, 44):
    control = acquire(density=0, seed=seed + 200)
    sample = acquire(diameter=70, seed=seed)
    false_rates.append([])
    recalls.append([])
    for multiplier in multipliers:
        level = baseline + multiplier * noise_scale
        empty = process(acquisition=control, threshold=level)
        measured = process(acquisition=sample, threshold=level)
        false_rates[-1].append((empty.number_of_triggers or 0) / 0.005)
        recalls[-1].append(recovery(result=measured))

# %%
# Pick a threshold from a stated blank-rate budget and report the resulting recovery. A
# quiet short blank gives limited evidence.

figure, (left, right) = panels(rows=1, columns=2)

trace(axis=left, x=multipliers, values=false_rates, marker="s", label="Blank")
left.signed_scale(axis="y", cofactor=100, ticks=[0, 100, 1000, 10000, 50000])
left.axes(
    title="Held-out blanks · 15 ms total",
    ylabel="Blank triggers/s",
)
trace(axis=right, x=multipliers, values=recalls, label="Recovery")
right.axes(title="70 nm spheres · index 1.39", ylabel="Matched arrivals (%)", ylim=(-3, 104))
for panel in (left, right):
    panel.reference(axis="x", start=5, color=colors[4], dash="dot")
    panel.axes(xlabel="Threshold above median (blank SD)")

figure.show()
