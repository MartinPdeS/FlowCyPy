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

import matplotlib.pyplot as plt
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
    (line,) = axis.plot(x, values.mean(axis=0), marker=marker, label=label, lw=2)
    axis.fill_between(
        x, values.min(axis=0), values.max(axis=0), color=line.get_color(), lw=0, alpha=0.16
    )


# %%
# Keep the trigger, size and flow rate fixed throughout the dilution series.
densities = np.array([10, 20, 50, 100, 200, 500, 1000])
rows = []
for seed in range(41, 44):
    for density in densities:
        acquisition = acquire(density=density * 1e6, seed=seed)
        result = process(acquisition=acquisition, threshold=threshold)
        occupancy = result.coincidence_statistics()
        occupied = occupancy["TriggerSegments"]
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

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

left.loglog(
    densities,
    results.groupby("density").input.mean(),
    "--",
    color=colors[4],
    label="One window per arrival",
)
trace(
    axis=left,
    x=densities,
    values=results.pivot(index="seed", columns="density", values="rate"),
    label="Recorded triggers",
)
left.set(title="Where counts depart from linearity", ylabel="Rate (thousands/s)")
left.legend(frameon=False)
trace(
    axis=right,
    x=densities,
    values=results.pivot(index="seed", columns="density", values="multiple"),
    marker="s",
    label="Multiple arrivals",
)
right.set(
    title="Coincidence among occupied windows", ylabel="Windows with ≥2 arrivals (%)", ylim=(-3, 104)
)
for panel in (left, right):
    panel.set_xscale("log")
    panel.set_xticks(densities, densities)
    panel.set_xlabel("Concentration (million particles/mL)")

plt.show()
