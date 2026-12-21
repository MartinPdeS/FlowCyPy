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

# %%
# Start with the unfiltered detector signal
# -----------------------------------------

instrument = facs_canto(
    optical_power=200 * ureg.mW,
    background_power=0.1 * ureg.nW,
    include_rin_noise=False,
    include_shot_noise=True,
)

instrument.opto_electronics.analog_processing = []  # Bypass the preset analog filters.
collection = instrument.fluidics.scatterer_collection

blank_beads = microbeads(
    name="Beads",
    diameter=100 * ureg.nm,
    refractive_index=1.39,
    concentration=0 * ureg.particle / ureg.mL,  # Keep the optical background without bead arrivals.
)
collection.add_population(blank_beads)

# %%
# Freeze one voltage threshold before comparing samples
# ------------------------------------------------------
# A separate 10 ms blank sets the baseline and noise scale. Keep that
# calibration fixed across all settings and independent test seeds.

blank = instrument.acquire(run_time=10 * ureg.ms, random_state=10)
voltage = blank.signal.analog["forward"].m_as("nV")
baseline = np.median(voltage)
noise_scale = np.std(voltage)

threshold = baseline + 5 * noise_scale  # Set the threshold once from the blank.

print(f"Threshold {threshold:.3f} nV")

# %%
# Apply the same trigger to each material and to three fresh blanks.

trigger = discriminator.FixedWindow(
    trigger_channel="forward",
    threshold=threshold * ureg.nV,
    pre_buffer=5,
    post_buffer=60,
    max_triggers=-1,  # Record every trigger.
)

locator = peak_locator.GlobalPeakLocator(compute_width=False)

processing = DigitalProcessing(discriminator=trigger, peak_locator=locator)

sizes = np.arange(35, 101, 5)
fractions = {}

for index in [1.59, 1.39]:
    values = []

    for seed in range(41, 44):
        row = []

        for size in sizes:
            beads = microbeads(
                name="Beads",
                diameter=size * ureg.nm,
                refractive_index=index,
                concentration=1e7 * ureg.particle / ureg.mL,
            )

            collection.populations = [beads]

            acquisition = instrument.acquire(run_time=5 * ureg.ms, random_state=seed)

            result = acquisition.process(digital_processing=processing)

            truth = result.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
            row.append(100 * truth.summary()["Recall"])

        values.append(row)

    fractions[index] = np.array(values)

collection.populations = [blank_beads]

controls = []

for seed in range(241, 244):
    acquisition = instrument.acquire(run_time=5 * ureg.ms, random_state=seed)
    controls.append(acquisition.process(digital_processing=processing))

print("Blank triggers in 15 ms", sum(run.number_of_triggers or 0 for run in controls))

# %%
# Report the first tested size meeting a prespecified recovery target for each material.
# Avoid a universal size cutoff.

figure, (left, right) = panels(rows=1, columns=2)

for row, (index, values) in enumerate(fractions.items()):
    values = np.asarray(values)

    line = left.series(
        sizes,
        values.mean(axis=0),
        mode="lines+markers",
        name=f"Index {index}",
        symbol=["circle", "square"][row],
        width=2,
    )
    left.band(sizes, values.min(axis=0), values.max(axis=0), color=line.line.color, opacity=0.16)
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
        x=50,
        y=row,
        text=f"{present:.1f}% matched",
        font_color="white" if present > 72 else "#192c43",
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
