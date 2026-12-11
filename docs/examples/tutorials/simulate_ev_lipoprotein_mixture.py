"""
Simulate an EV and lipoprotein mixture
======================================

Use the built-in exosome and very-low-density lipoprotein (VLDL) presets
for a simulated 488 nm FACSCanto acquisition. Compare a short view of the
analog detector signals with paired peak heights from the full acquisition.
"""

# %%
import matplotlib.pyplot as plt
from FlowCyPy.samples import lipoproteins, vesicles
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.units import ureg

instrument = facs_canto(
    optical_power=200 * ureg.milliwatt,
    threshold=100 * ureg.picovolt,
    include_shot_noise=False,
    include_rin_noise=False,
)
concentration = 5e7 * ureg.particle / ureg.milliliter
exosomes = vesicles.exosome(concentration=concentration)
vldl = lipoproteins.vldl(concentration=concentration)
instrument.fluidics.scatterer_collection.add_population(exosomes, vldl)

record = instrument.run(run_time=400 * ureg.microsecond, random_state=42)

# %%
# Show both detector signals and the simulated particle arrivals on a shared time axis.
analog_figure = record.plot_analog(title="Detector signals and particle arrivals", figure_size=(6.3, 4.3))
time_unit = record.signal.analog.time_units
window_end = (100 * ureg.microsecond).m_as(time_unit)
analog_figure.axes[0].set_xlim(0, window_end)
plt.show()

# %%
# Plot paired peak heights and the distribution of each channel's peak heights.
peak_figure = record.plot_peaks(
    x=("forward", "Height"),
    y=("side", "Height"),
    title="Paired scatter peaks",
    xlabel="Forward-scatter peak (ADC counts)",
    ylabel="Side-scatter peak (ADC counts)",
    marginal_nbins=12,
    figure_size=(5.0, 4.3),
)
peak_figure.subplots_adjust(left=0.19, bottom=0.14, top=0.90)
plt.show()
