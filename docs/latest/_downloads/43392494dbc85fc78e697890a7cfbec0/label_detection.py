"""
How dim can a labeled population be and still separate from controls?
=====================================================================

Sweep dye loading on identical beads. Define the positive gate from unlabeled
controls and apply it to paired simulations. Set the detector current noise density
to 0.707 fA/√Hz, about 0.01 nV RMS at 2 MHz bandwidth and 10 V/A gain.

Arrival-centered windows estimate optical separation for known particles. This
excludes losses at the scatter trigger.
"""

from FlowCyPy.plotting import panels
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.detectors.photomultipliers import pmt
from FlowCyPy.fluorescence import Bandpass, Label
from FlowCyPy.dyes import fitc

loadings = [0, 1, 3, 10, 30, 100, 300, 1000]
samples = []

for loading in loadings:
    instrument = facs_canto(include_shot_noise=True, include_rin_noise=False)

    detector = pmt(
        name="green",
        phi_angle=90 * ureg.degree,
        numerical_aperture=0.8,
        signals=("fluorescence",),
        optical_filter=Bandpass(center=530 * ureg.nm, width=30 * ureg.nm),
        dark_current=0 * ureg.ampere,
        current_noise_density=0.707 * ureg.femtoampere / ureg.hertz**0.5,
    )

    optics = instrument.opto_electronics
    optics.detectors = [*optics.detectors, detector]
    settings = {"molecules_per_area": loading / (np.pi * (300 * ureg.nm) ** 2)}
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

    peaks = record.analog_peaks(
        detector="green", half_window=2 * ureg.us, minimum_separation=8 * ureg.us
    )
    samples.append(peaks["Height"].m_as("nV"))

gate = np.percentile(samples[0], 99)

# %%
# A finite control sample limits how precisely we know the tail of the blank distribution.

figure, (left, right) = panels(rows=1, columns=2)

for i in [0, 2, 4, 5]:
    left.series(
        np.sort(samples[i]),
        np.arange(1, len(samples[i]) + 1) / len(samples[i]),
        name=f"{loadings[i]} labels",
        shape="hv",
    )

left.reference(axis="x", start=gate, color="#596273", dash="dash")
left.axes(
    title="Control and stained beads", xlabel="Green maximum (nV)", ylabel="Cumulative fraction"
)
right.axes(xscale="log")
right.series(
    loadings[1:],
    [100 * np.mean(x > gate) for x in samples[1:]],
    mode="lines+markers",
    symbol="circle",
)
right.axes(
    title="Above the control’s 99th percentile",
    xlabel="Mean labels per bead",
    ylabel="Isolated beads above gate (%)",
    ylim=(-3, 103),
)

figure.show()
