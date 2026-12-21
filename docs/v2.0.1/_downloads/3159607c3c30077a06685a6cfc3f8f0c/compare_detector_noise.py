"""
Compare optical power with detector noise
=========================================

How much of the variation in a detector reading comes from the particles?
Keep the same particles and trajectories while adding noise to a forward
detector and three side collection modes.
"""

import numpy as np
import plotly.graph_objects as go
import FlowCyPy as fcp
from FlowCyPy.units import ureg

# %%
# Define the sample and beam
# --------------------------
# The two populations use illustrative sphere distributions. Their equal
# concentrations give both populations similar weight in the plot.

concentration = 1e8 * ureg.particle / ureg.mL
vesicles = fcp.samples.EV(concentration=concentration)
lipoproteins = fcp.samples.VLDL(concentration=concentration)

sample = fcp.Sample(populations=[vesicles, lipoproteins], medium_refractive_index=1.33)

cell = fcp.fluidics.CellGeometry(width=250 * ureg.um, height=250 * ureg.um)

flow = fcp.fluidics.FlowSettings(
    flow_cell=cell,
    sample_flow=60 * ureg.uL / ureg.minute,
    sheath_flow=30 * ureg.mL / ureg.minute,
)

beam = fcp.optics.GaussianBeam(
    wavelength=488 * ureg.nm,
    power=20 * ureg.mW,
    waist_y=20 * ureg.um,
    waist_z=5 * ureg.um,
)

# %%
# Choose the four channels
# ------------------------
# Both numerical apertures are dimensionless. The forward stop blocks
# the central cone. At 90 degrees an ideal lantern sends each spatial
# mode to its own photodiode.

diode = fcp.electronics.Photodiode(responsivity=0.4 * ureg.A / ureg.W)
aperture = fcp.optics.Aperture(angle=0 * ureg.degree, numerical_aperture=0.2, obscuration=0.03)
forward = fcp.Channel(name="FSC", collection=aperture, detector=diode)

lantern = fcp.optics.PhotonicLantern(
    angle=90 * ureg.degree,
    numerical_aperture=0.3,
    modes=("LP01", "LP11a", "LP11b"),
)

side = lantern.channels(prefix="SSC", detector=diode)

instrument = fcp.FlowCytometer(fluidics=flow, illumination=beam, channels=[forward, *side])

experiment = fcp.Experiment(sample=sample, cytometer=instrument)

# %%
# Compare the same arrivals
# -------------------------
# Each row represents one particle. The optical model returns watts.
# The statistical model estimates a voltage for each isolated pulse,
# before triggering or digitization.

run = experiment.configured(duration=2 * ureg.ms, seed=42)
noise = fcp.NoiseModel(bandwidth=2 * ureg.MHz)

optical = run.run(model="optical")
measured = run.run(model="statistical", noise=noise)
np.testing.assert_array_equal(optical.events.position.m_as("m"), measured.events.position.m_as("m"))

print(optical.dataset().feature_names)
print(measured.statistics.shape)

# %%
# Read the forward detector
# -------------------------
# The line gives the noiseless voltage at the configured responsivity and
# amplifier gain. The vertical spread shows the effect of noise for a given
# incident power. The horizontal bands correspond to integer photon counts
# in the noise model's 0.25 µs integration interval. Use the temporal model
# to study missed or overlapping pulses.

power = optical.optical["FSC"].power
gain = instrument.opto_electronics.amplifier.gain
ideal = (power * diode.responsivity * gain).to("pV")

figure = go.Figure()

for population, color in zip(sample.populations, ("#007F7B", "#C84D15"), strict=True):
    selected = optical.events.population == population.name
    figure.add_scatter(
        x=power[selected].m_as("pW"),
        y=measured.statistics[selected, 0].m_as("pV"),
        mode="markers",
        name=population.name,
        marker_color=color,
        marker_opacity=0.55,
    )

figure.add_scatter(x=[0, power.m_as("pW").max()], y=[0, ideal.magnitude.max()], mode="lines", line_color="#243B5A", name="Ideal")
figure.update_layout(
    template="plotly_white",
    title="Isolated particle readings at 2 MHz noise bandwidth",
    xaxis_title="Forward power (pW)",
    yaxis_title="Forward voltage (pV)",
    legend_orientation="h",
    legend_y=1.1,
)

figure.show()
