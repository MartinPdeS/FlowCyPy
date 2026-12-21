"""
What size would a bead calibration assign to a vesicle?
=======================================================

Build a scatter-to-diameter curve for reference beads. Apply it to spheres of known
lower refractive index and compare with truth.

The dotted line is the signal of a 120 nm low-index sphere. This optical calibration
neglects electronic noise and masks values outside the first increasing branch.
"""

from FlowCyPy.plotting import panels, COLORS as colors
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems import ScatterChannel, ScatterSystem
from FlowCyPy.response import sphere_power

channel = ScatterChannel(
    name="Scatter", phi_angle=90 * ureg.degree, numerical_aperture=0.65, sampling=400
)

system = ScatterSystem(wavelength=488 * ureg.nm, channels=(channel,))

instrument = system(optical_power=20 * ureg.mW)
sizes = np.linspace(30, 200, 171)

reference = sphere_power(
    instrument=instrument, detector="Scatter", diameter=sizes * ureg.nm, refractive_index=1.59
).m_as("pW")

low_index = sphere_power(
    instrument=instrument, detector="Scatter", diameter=sizes * ureg.nm, refractive_index=1.39
).m_as("pW")
# Use only the first increasing branch to obtain a unique calibration.
end = next(iter(np.flatnonzero(np.diff(reference) <= 0) + 1), len(sizes))
equivalent = np.interp(low_index, reference[:end], sizes[:end], left=np.nan, right=np.nan)

print("Outside calibration", np.count_nonzero(~np.isfinite(equivalent)))

# %%
# Quantify material-dependent bias. Mark ambiguous or out-of-range inversions instead of
# extrapolating.

figure, (left, right) = panels(rows=1, columns=2)

left.axes(yscale="log")
left.series(sizes, reference, name="Index 1.59")
left.axes(yscale="log")
left.series(sizes, low_index, name="Index 1.39")
left.reference(axis="y", start=low_index[90], color=colors[4], dash="dot")
left.axes(title="Same detector · 488 nm", xlabel="True diameter (nm)", ylabel="Side scatter (pW)")
right.series(
    sizes,
    equivalent - sizes,
)
right.reference(axis="y", start=0, color=colors[4], dash="dash")
right.axes(
    title="Lower-index sample",
    xlabel="True diameter (nm)",
    ylabel="Bead-equivalent minus true size (nm)",
)

figure.show()
