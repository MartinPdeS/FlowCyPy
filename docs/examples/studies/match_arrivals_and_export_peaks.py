"""
Match individual particles and exchange peak tables
===================================================

Several particles can share a trigger even when the peak finder returns only
one maximum. Enable laser intensity noise and shot noise to test the timing
match on a noisy signal. The 100 pV threshold is illustrative.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from FlowCyPy.io import read_fcs
from FlowCyPy.plotting import panels
from FlowCyPy.plotting.distributions import histogram
import plotly.graph_objects as go
from FlowCyPy.samples import lipoproteins, vesicles
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.units import ureg

instrument = facs_canto(
    optical_power=200 * ureg.milliwatt,
    threshold=100 * ureg.picovolt,
    include_shot_noise=True,
    include_rin_noise=True,
)

concentration = 5e7 * ureg.particle / ureg.milliliter
exosomes = vesicles.exosome(concentration=concentration)
vldl = lipoproteins.vldl(concentration=concentration)
instrument.fluidics.scatterer_collection.add_population(exosomes, vldl)

record = instrument.run(run_time=15 * ureg.millisecond, random_state=42)

# %%
# Match peaks to simulated arrivals
# ---------------------------------
# Each peak can explain one arrival within its segment and each arrival can
# be used once across overlapping segments. The assignment maximizes the
# number of matches, then minimizes total absolute timing error. The tolerance
# includes any filter delay. Choose it from timing calibration for your system.

truth = record.match_ground_truth(detector="forward", tolerance=0.5 * ureg.microsecond)

print(truth.summary())
print(truth.efficiency())

figure, (left, right) = panels(rows=1, columns=2)
pairs = record.peaks.get_flattened_dataframe().set_index(["SegmentID", "PeakID"])
record.plot_peaks(
    x="forward", y="side", panel=left, labels=truth.population_labels(), title="Single-arrival labels"
)
rates = truth.efficiency()
positions = np.arange(len(rates))

for label, offset, color in [("Capture", -0.17, "#3458ae"), ("Recall", 0.17, "#007d79")]:
    bars = right.add(
        go.Bar(
            x=np.atleast_1d(rates[label] * 100),
            y=np.atleast_1d(positions + offset),
            name=label,
            showlegend=True,
            orientation="h",
            width=0.31,
            marker_color=color,
        )
    )
    bars.update(texttemplate="%{x:.1f}%", textposition="outside")

right.axes(
    yticks=positions,
    yticklabels=rates.index,
    xlim=(0, 110),
    title="All simulated arrivals",
    xlabel="Fraction of arrivals (%)",
)

figure.show()

# %%
# Inspect possible merges and splits
# ----------------------------------
# Multiple candidates indicate timing ambiguity. Timing alone cannot establish
# whether a pair of physical pulses actually merged. Inspect signed errors in
# seconds and compare the underlying waveforms when interpreting these flags.

print(truth.peaks.query("Candidates > 1").head())
print(truth.events.query("Candidates > 1").head())

figure, (left, right) = panels(rows=1, columns=2)
errors = truth.peaks.TimingError.dropna() * 1e6
left.add(
    histogram(
        values=errors,
        edges=np.histogram_bin_edges(errors, bins=np.linspace(-0.5, 0.5, 41)),
        marker_color="#007d79",
        showlegend=False,
    )
)
left.axes(title=f"{len(errors)} matched peaks", ylabel="Matched peaks")
right.series(
    errors, pairs.loc[errors.index, "forward-H"], mode="markers", color="#007d79", size=4.7, opacity=0.5
)
right.axes(title="Timing and brightness", ylabel="Forward height (counts)")

for axis in (left, right):
    axis.reference(axis="x", start=0, color="#c55520", dash="dash")
    axis.axes(xlabel="Peak minus arrival (µs)", xlim=(-0.5, 0.5))

figure.show()

# %%
# Read back the detector table
# ----------------------------
# The FCSBridge dataset stores the measured peak features, without simulated
# population labels. Each row represents a segment and a peak rank. For
# multi-peak locators the ranks are ordered by height within each detector
# and may refer to different particles. Indices are local sample positions.

with TemporaryDirectory() as directory:
    path = Path(directory) / "mixture.FCS"
    record.export_fcs(path=path, cytometer="FACSCanto simulation")

    dataset = read_fcs(path=path)
    measured = dataset.to_dataframe()

    print(measured.head())
    np.testing.assert_array_equal(measured.to_numpy(), record.peaks.get_flattened_dataframe().to_numpy())
