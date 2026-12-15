"""
Recover a drifting baseline
===========================

Compare the same waveform before and after baseline restoration. Exclude
initialization transients explicitly.

Add a known drift to the simulated raw voltage. Remove the median residual in each
series before comparing variation with the drift-free reference.
"""

from FlowCyPy.plotting import panels
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.opto_electronics import circuits


def acquire(
    *, diameter=100, index=1.39, density=1e7, duration=5, seed=42, power=200, background=0.1, noise=True
):
    """Simulate a raw waveform for identical spheres.

    Parameters
    ----------
    diameter, index, density : float
        Diameter in nm, particle index and concentration in particles/mL.
    duration, seed : int
        Duration in ms and random seed.
    power, background : float
        Laser power in mW and background in nW.
    noise : bool
        Include shot noise.

    Returns
    -------
    RunRecord
        Unfiltered acquisition with the laser intensity noise disabled.
    """
    instrument = facs_canto(
        optical_power=power * ureg.mW,
        background_power=background * ureg.nW,
        include_rin_noise=False,
        include_shot_noise=noise,
    )
    instrument.opto_electronics.analog_processing = []
    sample = microbeads(
        name="Beads",
        diameter=diameter * ureg.nm,
        refractive_index=index,
        concentration=density * ureg.particle / ureg.mL,
    )
    instrument.fluidics.scatterer_collection.add_population(sample)
    return instrument.acquire(run_time=duration * ureg.ms, random_state=seed)


record = acquire(duration=1)
signal = record.signal.analog
time = signal["Time"].m_as("us")
reference = signal["forward"].m_as("nV")
drift = 1.5 * np.sin(2 * np.pi * time / 700)
observed = reference + drift
servo = circuits.BaselineRestorationServo(time_constant=15 * ureg.us)
corrected = servo.process(signal=observed * ureg.nV, sampling_rate=10 * ureg.MHz).m_as("nV")
steady = time > 75

# %%
# Check whether dim pulses are lost when the baseline changes.

figure, (left, right) = panels(rows=1, columns=2)

left.series(time, observed, name="Input", width=0.8)
left.series(time, observed - corrected, name="Estimated baseline")
left.axes(title="Added sinusoidal drift", xlabel="Time (µs)", ylabel="Voltage (nV)")
for values, label in [(observed, "Before"), (corrected, "After")]:
    residual = values - reference
    right.series(time[steady], (residual - np.median(residual[steady]))[steady], name=label)
right.axes(title="Residual after five time constants", xlabel="Time (µs)", ylabel="Centered error (nV)")

figure.show()
