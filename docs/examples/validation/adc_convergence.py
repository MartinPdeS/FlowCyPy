"""
Verify time sampling and digitization convergence
=================================================

Repeat a known pulse with finer sampling and greater bit depth. Keep the physical
analysis interval fixed.

An analytical 73.2 mV Gaussian with 0.37 µs standard deviation peaks between samples.
Phase and quantization can make errors nonmonotone.
"""

from FlowCyPy.plotting import panels
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.opto_electronics import Digitizer


rates = np.array([2, 4, 8, 16, 32, 64, 128])
center = 5.137
width = 0.37
amplitude = 73.2
exact_area = amplitude * width * np.sqrt(2 * np.pi)

# %%
# Distinguish temporal sampling error from amplitude quantization.

figure, (left, right) = panels(rows=1, columns=2)

for bits, marker in [(8, "o"), (12, "s"), (16, "^")]:
    errors = []

    for rate in rates:
        times = np.arange(10 * rate) / rate
        input_signal = amplitude * np.exp(-0.5 * ((times - center) / width) ** 2)

        digitizer = Digitizer(
            sampling_rate=int(rate) * ureg.MHz,
            bit_depth=bits,
            min_voltage=0 * ureg.mV,
            max_voltage=100 * ureg.mV,
            use_auto_range=False,
            output_signed_codes=False,
        )

        reconstructed = digitizer.digitize_signal(input_signal * ureg.mV) * (100 / (2**bits - 1))
        errors.append(
            [
                abs(times[np.argmax(reconstructed)] - center) * 1000,
                100 * abs(reconstructed.sum() / rate / exact_area - 1),
                100 * abs(reconstructed.max() / amplitude - 1),
            ]
        )

    timing, area, height = np.array(errors).T

    print(bits, "bits · absolute height error (%)", height)
    left.series(
        1000 / rates,
        timing,
        mode="lines+markers",
        name=f"{bits} bits",
        symbol={"o": "circle", "s": "square", "^": "triangle-up", "x": "x"}[marker],
    )
    right.series(
        1000 / rates,
        area,
        mode="lines+markers",
        symbol={"o": "circle", "s": "square", "^": "triangle-up", "x": "x"}[marker],
    )

left.axes(title="Time of largest sample", ylabel="Absolute timing error (ns)")
right.axes(title="Rectangle-rule integral", ylabel="Absolute area error (%)", yscale="log")

for axis in (left, right):
    axis.axes(xlabel="Sample spacing (ns)", xscale="log")

figure.show()
