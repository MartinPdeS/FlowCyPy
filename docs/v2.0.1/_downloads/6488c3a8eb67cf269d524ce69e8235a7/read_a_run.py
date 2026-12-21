"""
Read the three tables in a run
==============================

Find the arrival rows, the samples grouped by segment and the peak rows indexed by
channel, segment and rank.

The highlighted window is the first matched arrival in the event table. The peak
index counts samples within this window.
"""

from FlowCyPy.plotting import panels, COLORS as colors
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

figure, (left, right) = panels(rows=1, columns=2)

left.series(
    time[selected],
    analog["forward"].m_as("nV")[selected],
)
left.reference(
    axis="x",
    start=offset.min(),
    stop=offset.max(),
    color=colors[0],
    opacity=0.12,
    name=f"Segment {segment}",
)
left.reference(axis="x", start=0, color=colors[1], dash="dash", name="Particle center")
left.axes(title="Filtered waveform", xlabel="Time from arrival (µs)", ylabel="Forward signal (nV)")
right.series(offset, window["forward"], shape="hvh")
right.series(
    offset[int(peak.Index)],
    peak.Height,
    mode="markers",
    name=f"Peak · {peak.Height:.0f} counts",
    color=colors[1],
)
right.axes(
    title="Samples retained by the trigger",
    xlabel="Time from arrival (µs)",
    ylabel="Forward signal (ADC counts)",
)

figure.show()
