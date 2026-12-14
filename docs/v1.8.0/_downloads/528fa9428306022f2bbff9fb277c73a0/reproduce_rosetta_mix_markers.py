"""
Compare Rosetta Mix marker peaks with CAL003
============================================

The RosettaX CAL003 standard contains twelve sizes of polystyrene bead in
water. Ten sizes scatter light only. The 140 nm and 380 nm populations also
emit green fluorescence. Simulate the whole mixture and compare the two marker
populations with the RosettaX analysis of a measured CAL003 acquisition.

The reference inputs are the
`Rosetta Mix definition <https://github.com/MartinPdeS/RosettaX/blob/48338de2098497540a46a5fe3ec6ab7faadcef6d/RosettaX/assets/scatterer_presets/02_rosetta_mix.json>`_
and the
`CAL003 Mixture fit <https://github.com/MartinPdeS/RosettaX/blob/48338de2098497540a46a5fe3ec6ab7faadcef6d/integration_tests/fixtures/rosetta/cal003.json>`_.
The fit assigns two marker centers and leaves the other scatter peaks unsized.
"""

from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LogNorm
from FlowCyPy.detectors.photomultipliers import pmt
from FlowCyPy.dyes import fitc
from FlowCyPy.fluorescence import Bandpass, Label
from FlowCyPy.fluidics import distributions, populations
from FlowCyPy.systems.bd import facs_canto_ii
from FlowCyPy.units import ureg

# %%
# Read the measured marker positions
# ----------------------------------
# Rows are dim and bright, respectively. The columns are fitted LALS(Peak)
# and 488Grn(Peak) in instrument units. Only the green ratio is used to set
# the simulation inputs. The scatter ratio is reserved for comparison.

reference_peaks = np.array([[73250.3693, 9365.0087], [1008683.3714, 324468.9736]])
reference_ratios = reference_peaks[1] / reference_peaks[0]

# %%
# Assemble the twelve-population sample
# -------------------------------------
# Use equal concentrations, an illustrative 8% diameter CV, and FITC as a
# surrogate dye. Set the 140 nm marker to 1,000 molecules at its nominal size.
# Scale the 380 nm marker's loading by the measured green ratio. Each marker
# has its own surface density, with Poisson labeling on individual beads.

diameters_nm = [70, 100, 125, 140, 147, 203, 296, 380, 400, 600, 799, 994]
marker_counts = {140: 1_000, 380: round(1_000 * reference_ratios[1])}
dye = fitc()

instrument = facs_canto_ii(background_power=4 * ureg.picowatt)
optics = instrument.opto_electronics
optical_filter = Bandpass(center=530 * ureg.nm, width=30 * ureg.nm)
green_detector = pmt(
    name="Green",
    phi_angle=90 * ureg.degree,
    numerical_aperture=0.8,
    signals=("fluorescence",),
    optical_filter=optical_filter,
)
optics.detectors = [*optics.detectors, green_detector]

for diameter_nm in diameters_nm:
    diameter = diameter_nm * ureg.nm
    labels = ()
    if diameter_nm in marker_counts:
        nominal_count = marker_counts[diameter_nm]
        density = nominal_count / (np.pi * diameter**2)
        label = Label(fluorophore=dye, molecules_per_area=density)
        labels = (label,)
    diameter_distribution = distributions.Normal(
        mean=diameter,
        standard_deviation=0.08 * diameter,
    )
    population = populations.SpherePopulation(
        name=f"{diameter_nm} nm",
        diameter=diameter_distribution,
        refractive_index=1.59,
        medium_refractive_index=1.333,
        concentration=1e7 * ureg.particle / ureg.milliliter,
        labels=labels,
    )
    instrument.fluidics.scatterer_collection.add_population(population)

# %%
# Compare the measured and simulated populations
# ----------------------------------------------
# The measured LALS and green channels come from an Apogee Micro-PLUS.
# Use FACSCanto II SSC as a proxy for LALS. For each simulated arrival at
# least 4 µs from its neighbors, take the maximum voltage within ±1 µs on
# each channel. These are isolated analog pulses without hardware triggering.
# The bundled :download:`measured peaks </../data/rosetta_cal003_measured_peaks.npz>`
# and :download:`simulated peaks </../data/rosetta_cal003_simulated_peaks.npz>`
# provide event-level reference data for the comparison.

peak_blocks = []
population_names = []
for seed in range(42, 50):
    record = instrument.acquire(run_time=5 * ureg.millisecond, random_state=seed)
    signal = record.signal.analog
    time = signal["Time"].m_as("microsecond")
    voltage = np.column_stack([signal[channel].m_as("volt") for channel in ("SSC", "Green")])
    arrivals = [events.get_quantity("Time").m_as("microsecond") for events in record.event_collection]
    names = np.repeat([events.name for events in record.event_collection], [len(times) for times in arrivals])
    times = np.concatenate(arrivals)
    order = np.argsort(times)
    times = times[order]
    gaps = np.diff(times, prepend=time[0], append=time[-1])
    isolated = (gaps[:-1] >= 4) & (gaps[1:] >= 4)
    starts = np.searchsorted(time, times[isolated] - 1)
    stops = np.searchsorted(time, times[isolated] + 1, side="right")
    peak_blocks.extend(voltage[start:stop].max(axis=0) for start, stop in zip(starts, stops, strict=True))
    population_names.extend(names[order][isolated])

peaks = np.asarray(peak_blocks)
population_names = np.asarray(population_names)
marker_peaks = np.array([np.median(peaks[population_names == f"{size} nm"], axis=0) for size in marker_counts])

# %%
# Put the dim marker at (1, 1) independently in each panel. The remaining
# displacement of the bright marker tests relative spacing. Both panels use
# identical bins and show the percentage of the respective sample per bin.
# Peaks outside the measured range are excluded from the plot and remain in
# the denominator. Crosses show both measured fitted centers in each panel.
#
# Place the :download:`CAL003 histogram </../data/rosetta_cal003_peak_histogram.npz>`
# beside a downloaded script. It bins the first 100,000 measured events.

directory = Path(globals().get("__file__", "example.py")).resolve().parent
histogram_path = directory / "rosetta_cal003_peak_histogram.npz"
if not histogram_path.is_file():
    histogram_path = directory.parents[1] / "data" / histogram_path.name
with np.load(histogram_path) as histogram:
    scatter_edges = histogram["scatter_edges"]
    green_edges = histogram["green_edges"]
    measured_counts = histogram["counts"]

scatter_bins = scatter_edges[::2] / reference_peaks[0, 0]
green_bins = green_edges[::2] / reference_peaks[0, 1]
relative_peaks = peaks / marker_peaks[0]
simulation_counts, _, _ = np.histogram2d(*relative_peaks.T, bins=(scatter_bins, green_bins))
measured_binned = measured_counts.reshape(len(scatter_bins) - 1, 2, len(green_bins) - 1, 2).sum(axis=(1, 3))
fractions = [100 * measured_binned / measured_counts.sum(), 100 * simulation_counts / len(peaks)]
norm = LogNorm(vmin=100 / measured_counts.sum(), vmax=max(values.max() for values in fractions))

# %%
figure, axes = plt.subplots(1, 2, sharex=True, sharey=True, layout="constrained", figsize=(10, 4))
for axis, values, title in zip(axes, fractions, ("Measured CAL003", "Simulated isolated beads"), strict=True):
    density = axis.pcolormesh(scatter_bins, green_bins, values.T, norm=norm)
    axis.scatter(*(reference_peaks / reference_peaks[0]).T, marker="x", label="CAL003 fit")
    axis.set(xscale="log", yscale="log", xlabel="Scatter peak / dim marker", title=title)
axes[0].set_ylabel("Green peak / dim marker")
axes[0].legend()
figure.colorbar(density, ax=axes, label="Events per bin (%)")
plt.show()

# %%
print(f"Simulated peaks in plotted range: {int(simulation_counts.sum())} of {len(peaks)} isolated beads")
simulated_ratios = marker_peaks[1] / marker_peaks[0]
for channel, reference, prediction in zip(("Scatter", "Green"), reference_ratios, simulated_ratios, strict=True):
    print(f"{channel} bright/dim: RosettaX {reference:.2f}, FlowCyPy {prediction:.2f}")
