"""
Separate labeling variability from detector noise
=================================================

Compare fixed versus sampled label counts and repeat with optical noise disabled and
enabled.

Spread is half the central 68% interval. Trajectory variation remains in all four
runs. Windows are centered on known arrival times.
"""

from FlowCyPy.plotting import panels
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.detectors.photomultipliers import pmt
from FlowCyPy.fluorescence import Bandpass, Label
from FlowCyPy.dyes import fitc

samples = []

for shot in (False, True):
    for sampled in (False, True):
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
            {"molecules_per_area": 500 / (np.pi * (300 * ureg.nm) ** 2)}
            if sampled
            else {"molecules_per_particle": 500}
        )

        labels = [Label(fluorophore=fitc(), **settings)]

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

# %%
# Attribute changes to the factors varied and report the interaction.

figure, (left, right) = panels(rows=1, columns=2)

for axis, offset in zip((left, right), (0, 2)):
    for i, name in enumerate(["Fixed", "Sampled"]):
        values = samples[offset + i]
        spread = np.diff(np.percentile(values, [16, 84]))[0] / 2
        axis.series(
            np.sort(values),
            np.arange(1, len(values) + 1) / len(values),
            name=f"{name} · spread {spread:.2g} nV",
            shape="hv",
        )

    axis.axes(
        title="Shot noise on" if offset else "Shot noise off",
        xlabel="Green maximum (nV)",
        ylabel="Cumulative fraction",
    )

figure.show()
