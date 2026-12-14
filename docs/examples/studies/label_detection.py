"""
How dim can a labeled population be and still separate from controls?
=====================================================================

Sweep dye loading on identical beads. Define the positive gate from unlabeled
controls and apply it to paired simulations. Add independent Gaussian read noise
with an illustrative 0.01 nV standard deviation per sample before finding maxima.

Arrival-centered windows estimate optical separation for known particles. This
excludes losses at the scatter trigger.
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
    voltage = voltage + rng.normal(0, 0.01, len(voltage))
    indices = np.searchsorted(signal["Time"].m_as("us"), isolated)
    return np.array([voltage[i - 20 : i + 21].max() for i in indices])


rng = np.random.default_rng(42)
loadings = [0, 1, 3, 10, 30, 100, 300, 1000]
samples = [green_peaks(loading=n, sampled=True, shot=True) for n in loadings]
gate = np.percentile(samples[0], 99)

# %%
# A finite control sample limits how precisely we know the tail of the blank distribution.

figure, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9), layout="constrained")
colors = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b")
for panel in figure.axes:
    panel.set_prop_cycle(color=colors)
    panel.set_axisbelow(True)
    panel.grid(axis="y", color="#e2e9ef", linewidth=0.8)
    panel.spines[["top", "right"]].set_visible(False)

for i in [0, 2, 4, 5]:
    left.ecdf(samples[i], label=f"{loadings[i]} labels")
left.axvline(gate, color="0.35", ls="--")
left.set(title="Control and stained beads", xlabel="Green maximum (nV)", ylabel="Cumulative fraction")
left.legend(frameon=False, fontsize=9)
right.semilogx(loadings[1:], [100 * np.mean(x > gate) for x in samples[1:]], "o-")
right.set(
    title="Above the control’s 99th percentile",
    xlabel="Mean labels per bead",
    ylabel="Isolated beads above gate (%)",
    ylim=(-3, 103),
)

plt.show()
