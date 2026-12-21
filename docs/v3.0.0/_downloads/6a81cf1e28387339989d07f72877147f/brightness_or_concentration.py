"""
Can I distinguish more vesicles from brighter vesicles?
=======================================================

Can a smaller number of larger spheres produce a similar count to many dim spheres?
Compare two monodisperse samples under the same threshold.

Choose the concentration of the brighter sample by matching a pilot count. Compare
independent test data with fixed ADC ranges so both samples share the same height scale.
"""

from FlowCyPy.plotting import COLORS, panels
import numpy as np
import pandas as pd
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.digital_processing import DigitalProcessing, discriminator, peak_locator


instrument = facs_canto(
    optical_power=200 * ureg.mW,
    background_power=0.1 * ureg.nW,
    include_rin_noise=False,
    include_shot_noise=True,
)

electronics = instrument.electronics

electronics.analog_processing = []  # Bypass the preset analog filters.
electronics.digitizer.use_auto_range = False  # Keep the ADC scale fixed across runs.
electronics.digitizer.set_channel_voltage_range("forward", 0 * ureg.nV, 2 * ureg.nV)
electronics.digitizer.set_channel_voltage_range("side", 0 * ureg.nV, 1 * ureg.nV)

trigger = discriminator.FixedWindow(
    trigger_channel="forward",
    threshold=0.351 * ureg.nV,
    pre_buffer=5,
    post_buffer=60,
    max_triggers=-1,  # Record every trigger.
)

locator = peak_locator.GlobalPeakLocator(compute_width=False)
instrument.digital_processing = DigitalProcessing(discriminator=trigger, peak_locator=locator)

# %%
# Compare the reference with each candidate using the same pilot seed.

candidates = np.arange(1, 4.1, 0.5) * 1e7
pilot_samples = [(70, 4e7)] + [(85, density) for density in candidates]
counts = []

for diameter, density in pilot_samples:
    sample = microbeads(
        name=f"{diameter} nm",
        diameter=diameter * ureg.nm,
        refractive_index=1.39,
        concentration=density * ureg.particle / ureg.mL,
    )

    instrument.fluidics.scatterer_collection.populations = [sample]

    pilot = instrument.run(run_time=5 * ureg.ms, random_state=12)
    counts.append(pilot.number_of_triggers)

reference = counts[0]
choice = candidates[np.argmin(abs(np.array(counts[1:]) - reference))]

# %%
# Use independent seeds to compare the two selected samples.

records = []

for diameter, density, seed in [(70, 4e7, 65), (85, choice, 66)]:
    sample = microbeads(
        name=f"{diameter} nm",
        diameter=diameter * ureg.nm,
        refractive_index=1.39,
        concentration=density * ureg.particle / ureg.mL,
    )

    instrument.fluidics.scatterer_collection.populations = [sample]
    records.append(instrument.run(run_time=5 * ureg.ms, random_state=seed))

# %%
# Use shared bins so the forward distributions are comparable.

dim, bright = records
heights = pd.concat([dim.peaks, bright.peaks]).xs("forward", level="Detector")["Height"]
edges = np.histogram_bin_edges(heights, bins=32)

figure, (left, right) = panels()

for record, label, color in [
    (dim, "70 nm · 40 million/mL", COLORS[0]),
    (bright, f"85 nm · {choice / 1e6:g} million/mL", COLORS[1]),
]:
    labels = pd.Series(label, index=record.peaks.xs("forward", level="Detector").index)
    record.plot_peaks(
        x="forward",
        y="side",
        panel=left,
        labels=labels,
        color=color,
        title="Detected heights in 5 ms",
    )
    record.plot_peaks(
        x="forward", panel=right, bins=edges, color=color, title="Forward height distribution"
    )

figure.update_layout(barmode="overlay")
figure.update_traces(opacity=0.6, selector=dict(type="bar"))

figure.show()
