"""
Export a reproducible parameter sweep
=====================================

Store settings, unit conventions, seeds, exposure and one result row per replicate in
a tidy CSV.

Use a persistent directory to retain the CSV after the script exits.
"""

import matplotlib.pyplot as plt
import pandas as pd
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.digital_processing import DigitalProcessing, discriminator, peak_locator
from pathlib import Path
from tempfile import TemporaryDirectory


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


rows = []
for power in [20, 50, 80, 110, 150, 200, 300]:
    for seed in range(3):
        result = process(acquisition=acquire(diameter=70, power=power, seed=seed))
        rows.append(
            dict(
                power_mW=power,
                seed=seed,
                duration_ms=5,
                diameter_nm=70,
                particles_per_mL=1e7,
                threshold_nV=0.351,
                windows=result.number_of_triggers or 0,
            )
        )
with TemporaryDirectory() as directory:
    path = Path(directory) / "sweep.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    saved = pd.read_csv(path)
saved["rate"] = saved.windows / saved.duration_ms

# %%
# Verify that a colleague can recover the plotted data without rerunning the optics.

figure, axis = plt.subplots(figsize=(7, 3.8), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)


summary = saved.groupby("power_mW").rate
axis.plot(summary.mean().index, summary.mean().values, lw=2.5, color=colors[0], label="Mean")
axis.scatter(
    saved.power_mW, saved.rate, color=colors[1], s=36, alpha=0.65, label="Individual runs", zorder=3
)
axis.set(
    title="70 nm beads · three runs per setting",
    xlabel="Laser power (mW)",
    ylabel="Recorded windows per ms",
    ylim=(0, None),
)
axis.legend(frameon=False)
plt.show()
