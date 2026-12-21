"""
Would a shorter wavelength help this assay?
===========================================

Compare 405 and 488 nm with identical angle, aperture, beam geometry and sample.
Hold the incident power at 20 mW.

Use the instrument’s shot noise, detector and amplifier to simulate 1,000
on-axis readings per size at 1 MHz. Set a voltage gate for each wavelength
from 10,000 blank samples with 10 pW background. This isolates optical response
from transit dynamics and triggering. Material dispersion is excluded.
"""

from FlowCyPy.plotting import panels
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems import ScatterChannel, ScatterSystem
from FlowCyPy.response import sphere_power
from FlowCyPy.electronics import Amplifier

rng = np.random.default_rng(42)
background = 10 * ureg.pW
sizes = np.arange(30, 251, 3)
trials = 1000
blank_samples = 10000

# %%
# Isolate wavelength from collection geometry. Comparing two different factory channels
# changes both.

figure, (left, right) = panels(rows=1, columns=2)

for wavelength in [405, 488]:
    channel = ScatterChannel(
        name="Scatter", phi_angle=90 * ureg.degree, numerical_aperture=0.65, sampling=400
    )

    system = ScatterSystem(wavelength=wavelength * ureg.nm, channels=(channel,))

    instrument = system(optical_power=20 * ureg.mW)

    optics = instrument.optics
    electronics = instrument.electronics
    optics.source.include_rin_noise = False
    optics.source.include_shot_noise = True
    electronics.amplifier = Amplifier(gain=10 * ureg.volt / ureg.ampere)
    electronics.digitizer.sampling_rate = 1 * ureg.MHz

    power = sphere_power(
        instrument=instrument, detector="Scatter", diameter=sizes * ureg.nm, refractive_index=1.39
    )

    signal = np.r_[np.zeros(blank_samples), np.repeat(power.m_as("pW"), trials)] * ureg.pW
    trace = {"Time": np.arange(signal.size) * ureg.us, "Scatter": background + signal}

    voltage = electronics.convert_optical_power_to_voltage(trace, optics=optics, random_generator=rng)["Scatter"].m_as(
        "nV"
    )

    threshold = np.percentile(voltage[:blank_samples], 99.9)
    samples = voltage[blank_samples:].reshape(len(sizes), trials)
    left.axes(yscale="log")
    left.series(sizes, power.m_as("pW"), name=f"{wavelength} nm")
    right.series(
        sizes,
        100 * np.mean(samples > threshold, axis=1),
    )

left.axes(title="20 mW at each wavelength", ylabel="Side scatter (pW)")
right.axes(title="Above the 99.9th blank percentile", ylabel="Trials above threshold (%)")

for axis in [left, right]:
    axis.axes(xlabel="Sphere diameter (nm)")

figure.show()
