"""
Pool independent acquisition batches
====================================

Consume bounded batches one at a time. Sum counts and exposure, including the final
partial batch.

Each batch has its own time origin and periodic boundaries. Accumulate exposure
before dividing, since each duration need not be equal.
"""

import matplotlib.pyplot as plt
import numpy as np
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
    diameter=75 * ureg.nm,
    refractive_index=1.39,
    concentration=2e7 * ureg.particle / ureg.mL,
)
instrument.fluidics.scatterer_collection.add_population(sample)

exposure = [0.0]
counts = [0]
for batch in instrument.stream(run_time=25 * ureg.ms, chunk_duration=3 * ureg.ms, random_state=44):
    exposure.append(exposure[-1] + batch.run_time.m_as("ms"))
    counts.append(counts[-1] + (batch.number_of_triggers or 0))
rate = counts[-1] / exposure[-1]

# %%
# Report the pooled rate and disclose filter resets and per-batch rounding.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)


duration = np.diff(exposure)
centers = np.asarray(exposure[:-1]) + duration / 2
left.bar(centers, np.diff(counts), width=0.9 * duration, color=colors[0])
left.bar(
    centers[-1],
    np.diff(counts)[-1],
    width=0.9 * duration[-1],
    color=colors[1],
    label=f"Final {duration[-1]:g} ms",
)
left.set(
    title=f"{counts[-1]} windows in {exposure[-1]:g} ms",
    xlabel="Elapsed exposure (ms)",
    ylabel="Windows per batch",
)
left.legend(frameon=False, loc="upper right")
left.set_ylim(0, 1.3 * np.max(np.diff(counts)))
right.scatter(centers, np.diff(counts) / duration, s=38, label="Batch rate")
right.plot(
    exposure[1:], np.divide(counts[1:], exposure[1:]), "o-", color=colors[1], label="Pooled so far"
)
right.set(
    title=f"Final pooled rate · {rate:.1f} per ms",
    xlabel="Elapsed exposure (ms)",
    ylabel="Windows per ms",
)
right.legend(frameon=False, fontsize=9)
plt.show()
