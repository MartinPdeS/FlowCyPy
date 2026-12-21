"""
Which collection angles separate two populations best?
======================================================

Vary aperture and collection angle independently for two populations with overlapping
sizes. Hold wavelength, gain and flow fixed.

Use 250 control beads to set a 95th percentile gate, then evaluate 250 fresh pairs.
FlowCyPy applies shot noise and the detector response to 1 µs samples with
10 pW of optical background. The same evaluation set selects the displayed
extremes. Each sample represents an on-axis measurement without triggering.
"""

from FlowCyPy.plotting import panels, COLORS as colors
import plotly.graph_objects as go
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems import ScatterChannel, ScatterSystem
from FlowCyPy.response import sphere_power
from FlowCyPy.electronics import Amplifier

rng = np.random.default_rng(42)
background = 10 * ureg.pW
angles = np.arange(20, 161, 35)
apertures = [0.2, 0.4, 0.6, 0.8]
diameters = rng.normal([180, 205], 15, size=(500, 2))
scores = np.zeros((len(apertures), len(angles)))
responses = {}
grid = np.linspace(110, 275, 45)

for i, aperture in enumerate(apertures):
    for j, angle in enumerate(angles):
        channel = ScatterChannel(
            name="Scatter", phi_angle=angle * ureg.degree, numerical_aperture=aperture, sampling=400
        )

        system = ScatterSystem(wavelength=488 * ureg.nm, channels=(channel,))

        instrument = system(optical_power=20 * ureg.mW)

        optics = instrument.optics
        electronics = instrument.electronics
        optics.source.include_rin_noise = False
        optics.source.include_shot_noise = True
        electronics.amplifier = Amplifier(gain=10 * ureg.volt / ureg.ampere)
        electronics.digitizer.sampling_rate = 1 * ureg.MHz

        power = sphere_power(
            instrument=instrument,
            detector="Scatter",
            diameter=grid * ureg.nm,
            refractive_index=1.39,
        )

        sampled = np.interp(diameters.ravel(), grid, power.m_as("pW")) * ureg.pW
        trace = {"Time": np.arange(sampled.size) * ureg.us, "Scatter": background + sampled}
        voltage = electronics.convert_optical_power_to_voltage(trace, optics=optics, random_generator=rng)
        readings = voltage["Scatter"].m_as("nV").reshape(diameters.shape)
        cutoff = np.percentile(readings[:250, 0], 95)
        scores[i, j] = 100 * np.mean(readings[250:, 1] > cutoff)
        responses[i, j] = (readings[250:], cutoff)

# %%
# The extremes include sampling variation. Validate a chosen angle on another run.

figure, (left, right) = panels(rows=1, columns=2)

mesh = left.add(go.Heatmap(z=np.asarray(scores), colorscale="viridis", showscale=True))
left.axes(
    xticks=range(len(angles)),
    xticklabels=angles,
    yticks=range(len(apertures)),
    yticklabels=apertures,
    xlabel="Angle (degrees)",
    ylabel="Numerical aperture",
    title="Target acceptance (%)",
)

for color, index in enumerate([scores.argmax(), scores.argmin()]):
    i, j = np.unravel_index(index, scores.shape)
    readings, cutoff = responses[i, j]

    for k in range(2):
        right.series(
            np.sort(readings[:, k] / cutoff),
            np.arange(1, len(readings[:, k] / cutoff) + 1) / len(readings[:, k] / cutoff),
            name=f"{angles[j]}° · NA {apertures[i]}" if k else None,
            color=colors[color],
            shape="hv",
            dash="solid" if k else "dash",
        )

right.reference(axis="x", start=1, color="#596273", width=1)
right.axes(
    xlabel="Voltage / cutoff",
    ylabel="Cumulative fraction",
    title="Target (solid) and control (dashed)",
)

figure.show()
