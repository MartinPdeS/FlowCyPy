"""
Build a mixture with known proportions
======================================

Set unequal concentrations for two populations. Trace the population labels through
the event collection. Give each size an illustrative 4.5% diameter CV.

Matched fractions use only assigned peaks. Print the absolute counts before comparing
proportions.
"""

from FlowCyPy.plotting import COLORS as colors
import plotly.graph_objects as go
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.fluidics import distributions


instrument = facs_canto(
    optical_power=200 * ureg.mW,
    background_power=0.1 * ureg.nW,
    threshold=0.4 * ureg.nV,
    include_rin_noise=True,
    include_shot_noise=True,
)
small_beads_diameter = distributions.Normal(
    mean=70 * ureg.nm,
    standard_deviation=70 * 0.045 * ureg.nm,
    low_cutoff=70 * 0.8 * ureg.nm,
)
small_beads = microbeads(
    name="70 nm",
    diameter=small_beads_diameter,
    refractive_index=1.39,
    concentration=3e7 * ureg.particle / ureg.mL,
)

large_beads_diameter = distributions.Normal(
    mean=110 * ureg.nm,
    standard_deviation=110 * 0.045 * ureg.nm,
    low_cutoff=110 * 0.8 * ureg.nm,
)
large_beads = microbeads(
    name="110 nm",
    diameter=large_beads_diameter,
    refractive_index=1.39,
    concentration=1e7 * ureg.particle / ureg.mL,
)

instrument.fluidics.scatterer_collection.add_population(small_beads, large_beads)
result = instrument.run(run_time=25 * ureg.ms, random_state=42)
truth = result.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
counts = truth.events.groupby("Population").Matched.agg(["size", "sum"])
counts["stock"] = {"70 nm": 3, "110 nm": 1}
print(counts)

# %%
# Compare the mixture at each stage using the same population order as the scatter plot.

composition = counts[["stock", "size", "sum"]].T
composition.index = [
    "Stock",
    f"Arrivals ({len(truth.events)})",
    f"Matched ({truth.summary()['Matched']})",
]
fractions = composition.div(composition.sum(axis=1), axis=0)
figure = go.Figure()
for population, shares in fractions.items():
    figure.add_bar(
        y=fractions.index,
        x=shares,
        name=population,
        orientation="h",
        texttemplate="%{x:.0%}",
        textposition="inside",
    )
figure.update_layout(
    template="plotly_white",
    colorway=colors,
    barmode="stack",
    xaxis_tickformat=".0%",
    title="Population composition through the acquisition",
)
figure.show()

# %%
# Locate the two components in the recorded windows. A window containing
# several particles can have a matched peak, so distinguish it from a
# single-arrival match when interpreting the population fractions above.

truth.plot_peaks(x="forward", y="side", color="Population").show()
