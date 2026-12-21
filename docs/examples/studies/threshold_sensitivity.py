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
# Replay each pair of waveforms at every threshold. The noise realization
# stays fixed as the trigger level changes.

beads = microbeads(
    name="Beads",
    diameter=70 * ureg.nm,
    refractive_index=1.39,
    concentration=1e7 * ureg.particle / ureg.mL,
)

multipliers = np.arange(2.5, 8.1, 0.5)
false_rates = []
recalls = []

for seed in range(41, 44):
    collection.populations = [blank_beads]

    control = instrument.acquire(run_time=5 * ureg.ms, random_state=seed + 200)

    collection.populations = [beads]

    sample = instrument.acquire(run_time=5 * ureg.ms, random_state=seed)

    false_rates.append([])
    recalls.append([])

    for multiplier in multipliers:
        level = baseline + multiplier * noise_scale

        trigger = discriminator.FixedWindow(
            trigger_channel="forward",
            threshold=level * ureg.nV,
            pre_buffer=5,
            post_buffer=60,
            max_triggers=-1,  # Record every trigger.
        )

        locator = peak_locator.GlobalPeakLocator(compute_width=False)

        processing = DigitalProcessing(discriminator=trigger, peak_locator=locator)

        empty = control.process(digital_processing=processing)
        measured = sample.process(digital_processing=processing)
        false_rates[-1].append((empty.number_of_triggers or 0) / 0.005)

        truth = measured.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
        recalls[-1].append(100 * truth.summary()["Recall"])

# %%
# Pick a threshold from a stated blank-rate budget and report the resulting recovery. A
# quiet short blank gives limited evidence.

figure, (left, right) = panels(rows=1, columns=2)

for panel, data, label, symbol in [
    (left, false_rates, "Blank", "square"),
    (right, recalls, "Recovery", "circle"),
]:
    values = np.asarray(data)

    line = panel.series(
        multipliers,
        values.mean(axis=0),
        mode="lines+markers",
        name=label,
        symbol=symbol,
        width=2,
    )
    panel.band(multipliers, values.min(axis=0), values.max(axis=0), color=line.line.color, opacity=0.16)

left.signed_scale(axis="y", cofactor=100, ticks=[0, 100, 1000, 10000, 50000])
left.axes(
    title="Held-out blanks · 15 ms total",
    ylabel="Blank triggers/s",
)
right.axes(title="70 nm spheres · index 1.39", ylabel="Matched arrivals (%)", ylim=(-3, 104))

for panel in (left, right):
    panel.reference(axis="x", start=5, color=colors[4], dash="dot")
    panel.axes(xlabel="Threshold above median (blank SD)")

figure.show()
