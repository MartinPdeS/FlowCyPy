"""
Define custom dyes and predict spectral spillover
=================================================

A nominal 530/30 channel has a center wavelength of 530 nm and a full width of
30 nm. Use two illustrative dye spectra to calculate how much of each dye's
emission enters that channel, including spillover from an orange-emitting dye.
"""

from FlowCyPy.plotting import panels
import plotly.graph_objects as go
import numpy as np
from FlowCyPy.detectors.photomultipliers import pmt
from FlowCyPy.fluorescence import Bandpass, Fluorophore, Label
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.units import ureg

# %%
# Specify photon counts in wavelength bins
# ----------------------------------------
# Each entry counts photons across a whole bin. The filter acts on the bin's
# representative wavelength, exactly as it does during a FlowCyPy acquisition.
# Both endpoints, 515 and 545 nm, pass the filter.

wavelengths = np.array([505, 515, 525, 535, 545, 555, 565, 575, 585]) * ureg.nm
# The cross sections are illustrative values at the 488 nm laser wavelength.
# Both dyes use prompt emission. To model a measured decay, also pass
# lifetime as a time quantity when constructing the fluorophore.
green_dye = Fluorophore(
    name="Green dye",
    absorption_cross_section=2e-20 * ureg.meter**2,
    quantum_yield=0.8,
    emission_wavelengths=wavelengths,
    photon_weights=(8, 15, 35, 25, 10, 5, 2, 0, 0),
)

orange_dye = Fluorophore(
    name="Orange dye",
    absorption_cross_section=1e-20 * ureg.meter**2,
    quantum_yield=0.6,
    emission_wavelengths=wavelengths,
    photon_weights=(0, 0, 2, 4, 7, 15, 28, 30, 14),
)

dyes = [green_dye, orange_dye]
bandpass = Bandpass(center=530 * ureg.nm, width=30 * ureg.nm)
transmitted = bandpass.transmits(wavelength=wavelengths)

# %%
# Calculate spillover into the green channel
# ------------------------------------------
# Normalize each dye to its own emitted photon count. The hard filter passes
# 85% of the green dye's photons and 13% of the orange dye's photons. These
# fractions describe spectral transmission before geometric collection and
# conversion to detector voltage.

figure, axes = panels(rows=2, columns=1, sharex=True, sharey=True)

for axis, dye in zip(axes, dyes, strict=True):
    fraction = np.asarray(dye.photon_weights)
    passed = fraction[transmitted].sum()
    axis.reference(axis="x", start=515, stop=545, opacity=0.12, name="530/30 passband")
    axis.add(go.Bar(x=wavelengths.m_as("nm"), y=100 * fraction))
    axis.axes(title=f"{dye.name} · {passed:.0%} of emitted photons transmitted")
    axis.axes(ylabel="Photons per bin (%)")

axes[-1].axes(xlabel="Emission wavelength (nm)")

figure.show()

# %%
# Predict the power ratio and check it with single-color controls
# ---------------------------------------------------------------
# Add a second channel centered at 570 nm with the same aperture and detector
# response. For a given dye on a single particle, brightness, label count and
# collection fraction cancel in the green/orange power ratio. Each photon
# contributes energy proportional to inverse wavelength. Use that weighting
# when predicting the ratio from the spectra.

instrument = facs_canto(include_shot_noise=False, include_rin_noise=False)
orange_filter = Bandpass(center=570 * ureg.nm, width=30 * ureg.nm)

filters = {
    "green": bandpass,
    "orange": orange_filter,
}

instrument.opto_electronics.detectors = [
    pmt(
        name=channel,
        phi_angle=90 * ureg.degree,
        numerical_aperture=0.8,
        signals=("fluorescence",),
        optical_filter=optical_filter,
        dark_current=0 * ureg.ampere,
    )
    for channel, optical_filter in filters.items()
]

for dye in dyes:
    label = Label(fluorophore=dye, molecules_per_particle=20_000)

    beads = microbeads(
        name=dye.name,
        diameter=300 * ureg.nm,
        refractive_index=1.59,
        concentration=1e8 * ureg.particle / ureg.milliliter,
        labels=[label],
    )
    instrument.fluidics.scatterer_collection.add_population(beads)

record = instrument.acquire(run_time=200 * ureg.microsecond, random_state=42)

for dye, events in zip(dyes, record.event_collection, strict=True):
    assert events.name == dye.name
    energy_weights = np.asarray(dye.photon_weights) / wavelengths.m_as("nm")
    orange_mask = filters["orange"].transmits(wavelength=wavelengths)
    predicted = energy_weights[transmitted].sum() / energy_weights[orange_mask].sum()
    measured = (events.get_quantity("green") / events.get_quantity("orange")).m_as("")
    np.testing.assert_allclose(measured, predicted)

    print(f"{events.name}: green/orange power ratio {measured.mean():.3f} (predicted {predicted:.3f})")

# %%
# Each ratio uses event-frame optical powers in watts. A voltage ratio from
# hardware also depends on the two channels' responsivities and amplifier gains.


# %%
# With zero optical background, normalize each dye by its primary channel.
powers = np.array(
    [
        [np.median(block.get_quantity(channel).m_as("pW")) for block in record.event_collection]
        for channel in filters
    ]
)

print("Single-stain medians (pW)", powers)
matrix = powers / np.diag(powers)

figure, (axis,) = panels(rows=1, columns=1)
axis.add(go.Heatmap(z=np.asarray(matrix), colorscale="Blues", zmin=0, zmax=1, showscale=False))
axis.axes(ylim=(len(matrix) - 0.5, -0.5))

for (row, column), value in np.ndenumerate(matrix):
    axis.note(x=column, y=row, text=f"{value:.1%}", font_color="white" if value > 0.5 else "#18334d")

axis.axes(
    xticks=[0, 1],
    xticklabels=[d.name for d in dyes],
    yticks=[0, 1],
    yticklabels=list(filters),
    ylabel="Channel",
    title="Optical spillover relative to primary channel",
)

figure.show()
