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
# Replay each waveform with two window lengths at the same voltage threshold.

sizes = np.arange(80, 201, 20)
fractions = {16: [], 60: []}
example_windows = {}

for seed in range(41, 44):
    runs = []

    for size in sizes:
        beads = microbeads(
            name="Beads",
            diameter=size * ureg.nm,
            refractive_index=1.39,
            concentration=1e7 * ureg.particle / ureg.mL,
        )

        collection.populations = [beads]
        runs.append(instrument.acquire(run_time=5 * ureg.ms, random_state=seed))

    for post in fractions:
        trigger = discriminator.FixedWindow(
            trigger_channel="forward",
            threshold=threshold * ureg.nV,
            pre_buffer=5,
            post_buffer=post,
            max_triggers=-1,  # Record every trigger.
        )

        locator = peak_locator.GlobalPeakLocator(compute_width=False)

        processing = DigitalProcessing(discriminator=trigger, peak_locator=locator)

        recalls = []

        for size, run in zip(sizes, runs, strict=True):
            result = run.process(digital_processing=processing)
            if seed == 43 and size == 160:
                example_windows[post] = result.signal.digital  # Keep the exact windows for the plot.

            truth = result.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
            recalls.append(100 * truth.summary()["Recall"])

        fractions[post].append(recalls)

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
    windows = example_windows[post]
    offsets = (windows["Time"].to_numpy() * windows.attrs["units"]["Time"]).m_as("us") - center
    near = offsets[abs(offsets) < 7]
    position = signal.max() * (1.17 + 0.16 * row)
    left.shape(
        type="line",
        x0=near.min(),
        x1=near.max(),
        y0=position,
        y1=position,
        line_color=colors[row],
        line_width=6,
    )
    values = np.asarray(values)

    line = right.series(
        sizes,
        values.mean(axis=0),
        mode="lines+markers",
        name=f"{post / 10:g} µs after crossing",
        symbol=["circle", "square"][row],
        width=2,
    )
    right.band(sizes, values.min(axis=0), values.max(axis=0), color=line.line.color, opacity=0.16)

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
