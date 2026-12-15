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
optics = instrument.opto_electronics
optics.analog_processing = []
optics.digitizer.use_auto_range = False
optics.digitizer.set_channel_voltage_range("forward", 0 * ureg.nV, 2 * ureg.nV)
optics.digitizer.set_channel_voltage_range("side", 0 * ureg.nV, 1 * ureg.nV)
instrument.digital_processing = DigitalProcessing(
    discriminator=discriminator.FixedWindow(
        trigger_channel="forward",
        threshold=0.351 * ureg.nV,
        pre_buffer=5,
        post_buffer=60,
        max_triggers=-1,
    ),
    peak_locator=peak_locator.GlobalPeakLocator(compute_width=False),
)


def measure(*, diameter, density, seed):
    """Run a pilot or test sample on the same instrument.

    Parameters
    ----------
    diameter, density : float
        Sphere diameter in nm and concentration in particles/mL.
    seed : int
        Random seed for the acquisition.

    Returns
    -------
    RunRecord
        Five milliseconds of acquisition with detected peaks.
    """
    sample = microbeads(
        name=f"{diameter} nm",
        diameter=diameter * ureg.nm,
        refractive_index=1.39,
        concentration=density * ureg.particle / ureg.mL,
    )
    instrument.fluidics.scatterer_collection.populations = [sample]
    return instrument.run(run_time=5 * ureg.ms, random_state=seed)


reference = measure(diameter=70, density=4e7, seed=12)
candidates = np.arange(1, 4.1, 0.5) * 1e7
rates = [measure(diameter=85, density=d, seed=12).number_of_triggers for d in candidates]
choice = candidates[np.argmin(abs(np.array(rates) - reference.number_of_triggers))]

# %%
# Use independent test acquisitions to compare the detected height pairs.
# The shared histogram bins make the two forward distributions comparable.

dim = measure(diameter=70, density=4e7, seed=65)
bright = measure(diameter=85, density=choice, seed=66)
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
