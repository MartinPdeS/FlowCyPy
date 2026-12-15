"""
Transfer a sample between instrument presets
============================================

Run the same bead definition on two named instruments. Inspect their channel names,
optical settings and digitizer bit depths. Give each bead population an illustrative
4.5% diameter CV and use the same random seed on both instruments.

The two 488 nm presets share reference electronics. Compare the modeled optical
response before interpreting ADC counts. This comparison does not rank real
instruments.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto_ii
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.fluidics import distributions
from FlowCyPy.systems.nanofcm import nanoanalyzer

sizes = [80, 120, 180, 240]

# %%
# List the settings that must be matched before interpreting a difference.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

for factory, label in [(facs_canto_ii, "FACSCanto II"), (nanoanalyzer, "NanoAnalyzer")]:
    instrument = factory(optical_power=20 * ureg.mW)
    for size in sizes:
        beads = microbeads(
            name=str(size),
            diameter=distributions.Normal(
                mean=size * ureg.nm,
                standard_deviation=0.045 * size * ureg.nm,
                low_cutoff=0.8 * size * ureg.nm,
            ),
            refractive_index=1.45,
            concentration=1e7 * ureg.particle / ureg.mL,
        )
        instrument.fluidics.scatterer_collection.add_population(beads)
    detector = next(item for item in instrument.opto_electronics.detectors if item.name == "SSC")
    print(
        label,
        detector.phi_angle,
        detector.numerical_aperture,
        instrument.opto_electronics.digitizer.bit_depth,
    )
    record = instrument.acquire(run_time=10 * ureg.ms, random_state=42)
    blocks = record.event_collection
    values = [block["SSC"].m_as("pW") for block in blocks]
    left.plot(sizes, [np.median(value) for value in values], "o-", label=label)

    # Exclude nearby arrivals from every population before measuring a
    # local maximum in the two microseconds around each 120 nm bead.
    times = np.sort(np.concatenate([block["Time"].m_as("us") for block in blocks]))
    gaps = np.diff(times, prepend=0, append=10000)
    isolated = times[np.minimum(gaps[:-1], gaps[1:]) > 4]
    arrivals = blocks[1]["Time"].m_as("us")
    keep = np.isin(arrivals, isolated)
    analog = record.signal.analog
    voltage = analog["SSC"].m_as("nV")
    indices = np.searchsorted(analog["Time"].m_as("us"), arrivals[keep])
    heights = np.array([voltage[i - 10 : i + 11].max() for i in indices])
    right.scatter(
        blocks[1]["Diameter"].m_as("nm")[keep], heights, s=18, alpha=0.7, linewidths=0, label=label
    )
left.set(
    title="Median response by size",
    xlabel="Nominal diameter (nm)",
    ylabel="Side scatter (pW)",
    yscale="log",
)
left.legend(frameon=False)
right.set(
    title="Inside the 120 nm population", xlabel="Sampled diameter (nm)", ylabel="Peak voltage (nV)"
)
right.legend(frameon=False)
plt.show()
