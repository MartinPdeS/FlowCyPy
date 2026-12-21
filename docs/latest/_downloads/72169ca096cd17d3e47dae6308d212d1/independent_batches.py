"""
Pool independent acquisition batches
====================================

Consume bounded batches one at a time. Sum counts and exposure, including the final
partial batch.

Each batch has its own time origin and periodic boundaries. Accumulate exposure
before dividing, since each duration need not be equal.
"""

from FlowCyPy.plotting import panels, COLORS as colors
import plotly.graph_objects as go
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

figure, (left, right) = panels(rows=1, columns=2)


duration = np.diff(exposure)
centers = np.asarray(exposure[:-1]) + duration / 2
left.add(
    go.Bar(
        x=np.atleast_1d(centers),
        y=np.atleast_1d(np.diff(counts)),
        showlegend=False,
        width=0.9 * duration,
        marker_color=colors[0],
    )
)
left.add(
    go.Bar(
        x=np.atleast_1d(centers[-1]),
        y=np.atleast_1d(np.diff(counts)[-1]),
        name=f"Final {duration[-1]:g} ms",
        showlegend=True,
        width=0.9 * duration[-1],
        marker_color=colors[1],
    )
)
left.axes(
    title=f"{counts[-1]} windows in {exposure[-1]:g} ms",
    xlabel="Elapsed exposure (ms)",
    ylabel="Windows per batch",
)
left.axes(ylim=(0, 1.3 * np.max(np.diff(counts))))
right.series(centers, np.diff(counts) / duration, mode="markers", name="Batch rate", size=8.3)
right.series(
    exposure[1:],
    np.divide(counts[1:], exposure[1:]),
    mode="lines+markers",
    name="Pooled so far",
    color=colors[1],
    symbol="circle",
)
right.axes(
    title=f"Final pooled rate · {rate:.1f} per ms",
    xlabel="Elapsed exposure (ms)",
    ylabel="Windows per ms",
)

figure.show()
