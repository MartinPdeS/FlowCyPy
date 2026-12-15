"""
Verify unit invariance
======================

Repeat an identical acquisition using nm versus µm, and µL/min versus mL/min. Keep the
seed fixed.

A relative tolerance of 10⁻¹⁰ allows unit-conversion roundoff while remaining far
below changes due to incorrect scale factors.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads


runs = []
for diameter, flow in [
    (100 * ureg.nm, 60 * ureg.uL / ureg.minute),
    (0.1 * ureg.um, 0.06 * ureg.mL / ureg.minute),
]:
    instrument = facs_canto(sample_volume_flow=flow)
    sample = microbeads(
        name="Beads",
        diameter=diameter,
        refractive_index=1.39,
        concentration=1e8 * ureg.particle / ureg.mL,
    )
    instrument.fluidics.scatterer_collection.add_population(sample)
    runs.append(instrument.acquire(run_time=2 * ureg.ms, random_state=42).event_collection[0])

# %%
# Check matching counts and compare residuals against a scale-aware tolerance.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

for axis, channel, unit in [(left, "Time", "µs"), (right, "forward", "pW")]:
    first, second = [block[channel].m_as(unit) for block in runs]
    np.testing.assert_allclose(first, second, rtol=1e-10, atol=0)
    axis.scatter(first, second - first, s=14, alpha=0.5)
    axis.axhline(0, color=colors[1], ls="--")
    axis.set(
        title=f"{channel} · {len(first)} pairs",
        xlabel=f"First calculation ({unit})",
        ylabel=f"Converted difference ({unit})",
    )

plt.show()
