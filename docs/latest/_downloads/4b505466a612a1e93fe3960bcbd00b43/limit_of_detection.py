"""
Which particles disappear below the trigger?
============================================

Sweep the diameter of two homogeneous sphere materials in the same medium. Use one
voltage threshold fixed from a blank.

Points are means across three 5 ms runs. Bands span the three runs, not confidence
intervals. The laser is set to 200 mW and analog filters are bypassed. Recovery
requires a one-to-one timing match within 0.5 µs. A short blank cannot establish a
very low false-trigger rate.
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


sizes = np.arange(35, 101, 5)
fractions = {}
for index in [1.59, 1.39]:
    values = []
    for seed in range(41, 44):
        row = []
        for size in sizes:
            sample = acquire(diameter=size, index=index, seed=seed)
            result = process(acquisition=sample, threshold=threshold)
            row.append(recovery(result=result))
        values.append(row)
    fractions[index] = np.array(values)
controls = [
    process(acquisition=acquire(density=0, seed=seed), threshold=threshold) for seed in range(241, 244)
]
print("Blank triggers in 15 ms", sum(run.number_of_triggers or 0 for run in controls))

# %%
# Report the first tested size meeting a prespecified recovery target for each material.
# Avoid a universal size cutoff.

figure, (left, right) = panels(rows=1, columns=2)

for row, (index, values) in enumerate(fractions.items()):
    trace(axis=left, x=sizes, values=values, label=f"Index {index}", marker=["o", "s"][row])
    present = values[:, sizes == 50].mean()
    right.shape(
        type="rect",
        x0=0,
        x1=100,
        y0=row - 0.225,
        y1=row + 0.225,
        fillcolor="#e7edf3",
        line_width=0,
        layer="below",
    )
    right.add(
        go.Bar(
            x=[present],
            y=[row],
            name=f"Index {index}",
            showlegend=False,
            orientation="h",
            width=0.45,
            marker_color=colors[row],
        )
    )
    right.note(
        x=50, y=row, text=f"{present:.1f}% matched", font_color="white" if present > 72 else "#192c43"
    )
left.axes(
    xlabel="Sphere diameter (nm)",
    ylabel="Matched arrivals (%)",
    title="Material changes sensitivity",
    ylim=(-3, 105),
)
right.axes(
    yticks=[0, 1],
    yticklabels=["Index 1.59", "Index 1.39"],
    xlim=(0, 100),
    xlabel="Matched arrivals (%)",
    title="50 nm spheres · 150 per material",
)

figure.show()
