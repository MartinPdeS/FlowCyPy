"""
What is actually inside my EV gate?
===================================

Define a gate on single-population controls and freeze it. Apply it to a held-out
vesicle and VLDL mixture at several mixing ratios.

The box covers the central 90% of each vesicle control channel. Use the same laser
intensity noise and shot noise settings for the control and the mixture. Multiple arrivals remain
unassigned to a single population.
"""

from FlowCyPy.plotting import panels
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples import lipoproteins, vesicles

# %%
# Start with a vesicle-only control. Reuse the same gate for each mixture.

features = ["forward-H", "side-H"]

for ratio in (0, 0.5, 2, 5):
    seed = 30 if ratio == 0 else 53  # Pair the mixture runs, keeping the control independent.

    instrument = facs_canto(
        optical_power=200 * ureg.mW,
        threshold=100 * ureg.pV,
        include_shot_noise=True,
        include_rin_noise=True,
    )

    adc = instrument.opto_electronics.digitizer
    adc.use_auto_range = False  # Keep the ADC scale fixed across runs.

    for name in ("forward", "side"):
        adc.set_channel_voltage_range(name, -0.5 * ureg.nV, 3 * ureg.nV)

    for preset, factor in [(vesicles.exosome, 1), (lipoproteins.vldl, ratio)]:
        if factor == 0:
            continue
        particle = preset(
            concentration=factor * 2e7 * ureg.particle / ureg.mL,
            minimum_diameter=0 * ureg.nm,
            maximum_diameter=1000 * ureg.nm,
        )
        if particle.get_effective_concentration().magnitude > 0:
            instrument.fluidics.scatterer_collection.add_population(particle)

    result = instrument.run(run_time=20 * ureg.ms, random_state=seed)

    truth = result.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)

    peaks = result.peaks.get_flattened_dataframe().set_index(["SegmentID", "PeakID"])
    peaks["source"] = truth.peaks.Population.fillna("Unmatched")
    occupancy = truth.events.TriggerID.value_counts()

    peaks.loc[
        peaks.index.get_level_values("SegmentID").isin(occupancy[occupancy > 1].index), "source"
    ] = "Multiple"

    if ratio == 0:
        low, high = np.percentile(peaks[features], [5, 95], axis=0)
        continue

    events = truth.events
    gate = ((peaks[features] >= low) & (peaks[features] <= high)).all(axis=1)
    target = peaks.source == "Exosome"

    print("VLDL / vesicle stock ratio", ratio, peaks.loc[gate, "source"].value_counts())
    print("Confirmed target recovery", (target & gate).sum() / (events.Population == "Exosome").sum())

# %%
# Read target recovery and gate composition separately. Use explicit arrivals for both
# populations.

figure, (left, right) = panels(rows=1, columns=2)

left.series(peaks["forward-H"], peaks["side-H"], mode="markers", color="#314667", size=4.9, opacity=0.5)

for (name, group), marker in zip(peaks.groupby("source"), ["o", "x", "s", "^"]):
    right.series(
        group["forward-H"],
        group["side-H"],
        mode="markers",
        name=f"{name} ({len(group)})",
        symbol={"o": "circle", "s": "square", "^": "triangle-up", "x": "x"}[marker],
        size=5.4,
        opacity=0.65,
    )

for panel, title in [(left, "Observed · 5 VLDL per vesicle"), (right, "Simulated window identity")]:
    panel.shape(
        type="rect", x0=low[0], x1=high[0], y0=low[1], y1=high[1], line_color="#183957", line_width=2
    )
    panel.axes(title=title, xlabel="Forward height (counts)", ylabel="Side height (counts)")

figure.show()
