"""
Interpret a peak-height histogram
=================================

Extract one channel of a single bead sample. Calculate the median, central interval
and coefficient of variation. Use a nominal diameter of 100 nm and an illustrative
4.5% diameter CV. Compare the upper tail with the number of arrivals per window.

The CV is the sample standard deviation divided by the mean. This distribution
describes triggered windows and can include coincidences.
"""

from FlowCyPy.plotting import panels, COLORS as colors
from FlowCyPy.plotting.distributions import histogram
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.fluidics import distributions


instrument = facs_canto(
    optical_power=200 * ureg.mW,
    threshold=0.4 * ureg.nV,
    background_power=0.1 * ureg.nW,
    include_rin_noise=True,
)
sample = microbeads(
    name="Reference",
    diameter=distributions.Normal(
        mean=100 * ureg.nm, standard_deviation=4.5 * ureg.nm, low_cutoff=80 * ureg.nm
    ),
    refractive_index=1.39,
    concentration=2e7 * ureg.particle / ureg.mL,
)
instrument.fluidics.scatterer_collection.add_population(sample)

record = instrument.run(run_time=40 * ureg.ms, random_state=42)

height = record.peaks.xs("forward", level="Detector")["Height"].to_numpy()
low, median, high = np.percentile(height, [10, 50, 90])
cv = height.std(ddof=1) / height.mean()

# %%
# Explain what the spread means and how a clipped tail would change it.

figure, (axis, right) = panels(rows=1, columns=2)


axis.reference(axis="x", start=low, stop=high, color=colors[0], opacity=0.12, name="Central 80%")
axis.add(
    histogram(
        values=height,
        edges=np.histogram_bin_edges(height, bins="fd"),
        marker_color=colors[0],
        showlegend=False,
    )
)
axis.reference(axis="x", start=median, color=colors[1], width=2, name=f"Median {median:,.0f}")
axis.axes(title=f"{len(height)} peaks · CV {cv:.1%}", xlabel="Forward height (counts)", ylabel="Windows")
truth = record.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
record.plot_peaks(
    x="forward", y="side", panel=right, labels=truth.population_labels(), title="Single-arrival matches"
)
figure.show()
