"""
Compare a truncated sample with its parent
==========================================

Set lower and upper diameter bounds on a fresh population and read its effective
concentration.

Use equal acquisition volumes and raw counts so removed particles remain visible in
the comparison.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples import vesicles


def sample_events(*, population, duration=5, seed=42):
    """Draw one event block for a population over duration in ms using the supplied seed."""
    instrument = facs_canto()
    instrument.fluidics.scatterer_collection.add_population(population)
    events = instrument.fluidics.generate_event_collection(
        run_time=duration * ureg.ms, sampling_rate=10 * ureg.MHz, random_state=seed
    )
    return events[0]


unit = ureg.particle / ureg.mL
density = 1e9 * unit
bounds = (65, 72)
parent = vesicles.exosome(concentration=density)
selected = vesicles.exosome(
    concentration=density, minimum_diameter=bounds[0] * ureg.nm, maximum_diameter=bounds[1] * ureg.nm
)

# %%
# Check that a renormalized histogram does not hide particle loss.

figure, axis = plt.subplots(figsize=(7, 3.8), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

axis.axvspan(*bounds, color=colors[0], alpha=0.1)
for sample, name in [(parent, "Stock"), (selected, "Retained")]:
    block = sample_events(population=sample)
    axis.hist(
        block["Diameter"].m_as("nm"),
        bins=np.arange(40, 81, 0.5),
        histtype="step",
        lw=2,
        label=f"{name} · {len(block):,}",
    )
axis.set(
    xlabel="Diameter (nm)",
    ylabel="Particles per 0.5 nm",
    title=f"Retained concentration · {selected.get_effective_concentration().m_as(unit):.2e} / mL",
)
axis.legend(frameon=False, loc="upper left")

plt.show()
