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

from FlowCyPy.plotting import panels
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

figure, (left, right) = panels(rows=1, columns=2)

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
    left.series(
        levels,
        center,
        mode="lines+markers",
        name=name,
        symbol={"o": "circle", "s": "square", "^": "triangle-up", "x": "x"}[marker],
    )
    left.band(levels, lower, upper, opacity=0.14)
    right.series(
        levels,
        elapsed,
        mode="lines+markers",
        name=name,
        symbol={"o": "circle", "s": "square", "^": "triangle-up", "x": "x"}[marker],
    )

left.axes(title="Median and central 80% of samples", ylabel="Background voltage (nV)")
right.axes(title="Single-run wall time", ylabel="Acquisition time (s)")

for panel in (left, right):
    panel.axes(xscale="log", xlabel="VLDL concentration (particles/mL)")

figure.show()
