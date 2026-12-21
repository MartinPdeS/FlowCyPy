"""
When does doubling the concentration stop doubling the count?
=============================================================

Run a dilution series of one bright bead population. Keep flow, thresholds and timing
fixed.

Points are means across three 5 ms runs. Bands span the three runs, not confidence
intervals. The laser is set to 200 mW and analog filters are bypassed. Count each
occupied window once. A window may contain multiple particles even if only one peak
is recorded.
"""

from FlowCyPy.plotting import panels, COLORS as colors
import numpy as np
import pandas as pd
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
# Keep the trigger, size and flow rate fixed throughout the dilution series.

trigger = discriminator.FixedWindow(
    trigger_channel="forward",
    threshold=threshold * ureg.nV,
    pre_buffer=5,
    post_buffer=60,
    max_triggers=-1,  # Record every trigger.
)

locator = peak_locator.GlobalPeakLocator(compute_width=False)

processing = DigitalProcessing(discriminator=trigger, peak_locator=locator)

densities = np.array([10, 20, 50, 100, 200, 500, 1000])
rows = []

for seed in range(41, 44):
    for density in densities:
        beads = microbeads(
            name="Beads",
            diameter=100 * ureg.nm,
            refractive_index=1.39,
            concentration=density * 1e6 * ureg.particle / ureg.mL,
        )

        collection.populations = [beads]

        acquisition = instrument.acquire(run_time=5 * ureg.ms, random_state=seed)

        result = acquisition.process(digital_processing=processing)
        occupancy = result.coincidence_statistics()
        rows.append(
            (
                density,
                seed,
                result.number_of_scatterers / 5,
                occupancy["TotalTriggerSegments"] / 5,
                100 * occupancy["CoincidenceRate"],
            )
        )

results = pd.DataFrame(rows, columns=["density", "seed", "input", "rate", "multiple"])

print(results.groupby("density").mean())

# %%
# Choose the range where a count can be scaled back to the original sample. State the
# allowed bias.

figure, (left, right) = panels(rows=1, columns=2)

left.axes(xscale="log", yscale="log")
left.series(
    densities,
    results.groupby("density").input.mean(),
    name="One window per arrival",
    color=colors[4],
    dash="dash",
)

for panel, metric, label, symbol in [
    (left, "rate", "Recorded triggers", "circle"),
    (right, "multiple", "Multiple arrivals", "square"),
]:
    values = results.pivot(index="seed", columns="density", values=metric).to_numpy()

    line = panel.series(
        densities,
        values.mean(axis=0),
        mode="lines+markers",
        name=label,
        symbol=symbol,
        width=2,
    )
    panel.band(densities, values.min(axis=0), values.max(axis=0), color=line.line.color, opacity=0.16)

left.axes(title="Where counts depart from linearity", ylabel="Rate (thousands/s)")
right.axes(
    title="Coincidence among occupied windows",
    ylabel="Windows with ≥2 arrivals (%)",
    ylim=(-3, 104),
)

for panel in (left, right):
    panel.axes(xscale="log")
    panel.axes(xticks=densities, xticklabels=densities)
    panel.axes(xlabel="Concentration (million particles/mL)")

figure.show()
