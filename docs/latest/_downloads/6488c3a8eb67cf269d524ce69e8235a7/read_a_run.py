"""
Read the three tables in a run
==============================

Find the arrival rows, the samples grouped by segment and the peak rows indexed by
channel, segment and rank.

The highlighted window is the first matched arrival in the event table. The peak
index counts samples within this window.
"""

import matplotlib.pyplot as plt
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads


instrument = facs_canto(
    optical_power=200 * ureg.mW,
    threshold=0.4 * ureg.nV,
    background_power=0.1 * ureg.nW,
    include_rin_noise=False,
)
sample = microbeads(
    name="Reference",
    diameter=100 * ureg.nm,
    refractive_index=1.39,
    concentration=2e7 * ureg.particle / ureg.mL,
)
instrument.fluidics.scatterer_collection.add_population(sample)

record = instrument.run(run_time=10 * ureg.ms, random_state=42)

analog = record.signal.analog
digital = record.signal.digital
peaks = record.peaks.xs("forward", level="Detector")
truth = record.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
arrival = truth.events.loc[truth.events.Matched].iloc[0]
segment = int(arrival.SegmentID)
center = (arrival.Time * truth.events.attrs.get("units", {}).get("Time", ureg.s)).m_as("us")
time = analog["Time"].m_as("us") - center
selected = abs(time) < 5
window = digital.loc[segment]
offset = (window["Time"].to_numpy() * digital.attrs["units"]["Time"]).m_as("us") - center
peak = peaks.loc[segment].iloc[0]
print(truth.events.head(), window.head(), peaks.head(), sep="\n")

# %%
# Explain why these tables have different row counts.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

left.plot(time[selected], analog["forward"].m_as("nV")[selected])
left.axvspan(offset.min(), offset.max(), color=colors[0], alpha=0.12, label=f"Segment {segment}")
left.axvline(0, color=colors[1], ls="--", label="Particle center")
left.set(title="Filtered waveform", xlabel="Time from arrival (µs)", ylabel="Forward signal (nV)")
left.legend(frameon=False)
right.step(offset, window["forward"], where="mid")
right.scatter(
    offset[int(peak.Index)],
    peak.Height,
    color=colors[1],
    zorder=4,
    label=f"Peak · {peak.Height:.0f} counts",
)
right.set(
    title="Samples retained by the trigger",
    xlabel="Time from arrival (µs)",
    ylabel="Forward signal (ADC counts)",
)
right.legend(frameon=False)

plt.show()
