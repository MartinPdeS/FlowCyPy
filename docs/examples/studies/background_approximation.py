"""
When is an unresolved background a good approximation?
======================================================

Compare explicit VLDL arrivals with a gamma approximation using 500 sampled
particles. Switch off laser and shot noise so the voltage variation comes from the
background model.

Compare background alone to isolate its voltage distribution. Each band describes
sample variation within one 2 ms acquisition, not uncertainty. Timings depend on the
machine.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples import lipoproteins
from FlowCyPy.fluidics import populations
from time import perf_counter


levels = [1e8, 5e8, 1e9, 2e9]

# %%
# Compare both the center and tails. A similar median does not establish agreement in rare
# excursions or target recovery.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

for name, marker in [("Explicit", "o"), ("Gamma", "s")]:
    quantiles = []
    elapsed = []
    for density in levels:
        instrument = facs_canto(
            optical_power=200 * ureg.mW, include_shot_noise=False, include_rin_noise=False
        )
        method = (
            populations.ExplicitModel()
            if name == "Explicit"
            else populations.GammaModel(number_of_samples=500)
        )
        background = lipoproteins.vldl(
            concentration=density * ureg.particle / ureg.mL, sampling_method=method
        )
        instrument.fluidics.scatterer_collection.add_population(background)
        start = perf_counter()
        run = instrument.acquire(run_time=2 * ureg.ms, random_state=42)
        elapsed.append(perf_counter() - start)
        quantiles.append(np.percentile(run.signal.analog["forward"].m_as("nV"), [10, 50, 90]))
    lower, center, upper = np.array(quantiles).T
    left.plot(levels, center, marker=marker, label=name)
    left.fill_between(levels, lower, upper, alpha=0.14)
    right.plot(levels, elapsed, marker=marker, label=name)
left.set(title="Median and central 80% of samples", ylabel="Background voltage (nV)")
left.legend(frameon=False)
right.set(title="Single-run wall time", ylabel="Acquisition time (s)")
for panel in (left, right):
    panel.set(xscale="log", xlabel="VLDL concentration (particles/mL)")

plt.show()
