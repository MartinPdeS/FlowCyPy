"""
Compare a truncated sample with its parent
==========================================

Set lower and upper diameter bounds on a fresh population and read its effective
concentration.

Use equal acquisition volumes and raw counts so removed particles remain visible in
the comparison.
"""

from FlowCyPy.plotting import panels, COLORS as colors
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

figure, (axis,) = panels(rows=1, columns=1)

axis.reference(axis="x", start=bounds[0], stop=bounds[1], color=colors[0], opacity=0.1)
for sample, name in [(parent, "Stock"), (selected, "Retained")]:
    block = sample_events(population=sample)
    counts, edges = np.histogram(block["Diameter"].m_as("nm"), bins=np.arange(40, 81, 0.5))
    axis.series(edges, np.r_[counts, counts[-1]], shape="hv", name=f"{name} · {len(block):,}")
axis.axes(
    xlabel="Diameter (nm)",
    ylabel="Particles per 0.5 nm",
    title=f"Retained concentration · {selected.get_effective_concentration().m_as(unit):.2e} / mL",
)

figure.show()
