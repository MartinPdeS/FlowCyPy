"""
Separate labeling variability from detector noise
=================================================

Compare fixed versus sampled label counts and repeat with optical noise disabled and
enabled.

Spread is half the central 68% interval. Trajectory variation remains in all four
runs. Windows are centered on known arrival times.
"""

import matplotlib.pyplot as plt
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.detectors.photomultipliers import pmt
from FlowCyPy.fluorescence import Bandpass, Label
from FlowCyPy.dyes import fitc


def green_peaks(*, loading, sampled, shot):
    """Measure isolated green maxima in nV.

    Parameters
    ----------
    loading : int
        Expected number of FITC molecules on a 300 nm sphere.
    sampled, shot : bool
        Sample surface counts and enable shot noise, respectively.

    Returns
    -------
    numpy.ndarray
        Maximum voltage within two microseconds of each isolated arrival.
    """
    instrument = facs_canto(include_shot_noise=shot, include_rin_noise=False)
    detector = pmt(
        name="green",
        phi_angle=90 * ureg.degree,
        numerical_aperture=0.8,
        signals=("fluorescence",),
        optical_filter=Bandpass(center=530 * ureg.nm, width=30 * ureg.nm),
        dark_current=0 * ureg.ampere,
    )
    optics = instrument.opto_electronics
    optics.detectors = [*optics.detectors, detector]
    settings = (
        {"molecules_per_area": loading / (np.pi * (300 * ureg.nm) ** 2)}
        if sampled
        else {"molecules_per_particle": loading}
    )
    labels = [Label(fluorophore=fitc(), **settings)] if loading else []
    beads = microbeads(
        name="Beads",
        diameter=300 * ureg.nm,
        refractive_index=1.59,
        concentration=2e7 * ureg.particle / ureg.mL,
        labels=labels,
    )
    instrument.fluidics.scatterer_collection.add_population(beads)
    record = instrument.acquire(run_time=10 * ureg.ms, random_state=42)
    arrivals = np.sort(record.event_collection[0].get_quantity("Time").m_as("us"))
    gaps = np.diff(np.r_[0, arrivals, 10000])
    isolated = arrivals[np.minimum(gaps[1:], gaps[:-1]) > 8]
    signal = record.signal.analog
    voltage = signal["green"].m_as("nV")
    indices = np.searchsorted(signal["Time"].m_as("us"), isolated)
    return np.array([voltage[i - 20 : i + 21].max() for i in indices])


samples = [
    green_peaks(loading=500, sampled=sampled, shot=shot)
    for shot in (False, True)
    for sampled in (False, True)
]

# %%
# Attribute changes to the factors varied and report the interaction.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

for axis, offset in zip((left, right), (0, 2)):
    for i, name in enumerate(["Fixed", "Sampled"]):
        values = samples[offset + i]
        spread = np.diff(np.percentile(values, [16, 84]))[0] / 2
        axis.ecdf(values, label=f"{name} · spread {spread:.2g} nV")
    axis.set(
        title="Shot noise on" if offset else "Shot noise off",
        xlabel="Green maximum (nV)",
        ylabel="Cumulative fraction",
    )
    axis.legend(frameon=False, fontsize=9)

plt.show()
