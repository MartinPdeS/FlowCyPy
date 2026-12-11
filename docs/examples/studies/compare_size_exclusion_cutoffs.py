"""
Compare size-exclusion cutoffs for vesicles and lipoproteins
============================================================

How does removing small particles change the detected scatter of an extracellular
vesicle (EV) and lipoprotein (LP) mixture? Model size-exclusion chromatography
as a sharp minimum diameter and compare four samples on the same simulated
BD FACSCanto II. The exosome and very-low-density lipoprotein (VLDL)
presets have characteristic diameters of 70 nm and 50 nm, respectively.
"""

import matplotlib.pyplot as plt
from FlowCyPy.fluidics import SheathFlowRate, populations
from FlowCyPy.samples import lipoproteins, vesicles
from FlowCyPy.systems.bd import facs_canto_ii
from FlowCyPy.units import ureg

# %%
# Define the four samples
# -----------------------
# The EV-only control shows what the instrument detects without lipoproteins.
# Both filtered mixtures start at the same concentrations as the unfiltered one.

scenarios = [
    ("Exosomes only", 0, False),
    ("Exosomes + VLDL", 0, True),
    ("35 nm cutoff", 35, True),
    ("70 nm cutoff", 70, True),
]

# %%
# Acquire each sample
# -------------------
# Use the preset's 488 nm laser and side-scatter trigger for all four runs.
# Fix the voltage range of each detector so one ADC count has the same
# meaning in every panel. The ranges resolve weak signals above the 100 nV
# background in this simulation. Apply the cutoff to each fresh population's diameter
# distribution. FlowCyPy uses its retained fraction to calculate the effective
# concentration for both explicit exosomes and gamma-sampled VLDL.

concentration_unit = ureg.particle / ureg.milliliter
maximum_diameter = 1000 * ureg.nanometer
peaks_by_sample = {}
for label, cutoff_nm, include_lipoproteins in scenarios:
    instrument = facs_canto_ii(
        optical_power=200 * ureg.milliwatt,
        background_power=10 * ureg.nanowatt,
        sheath_volume_flow=SheathFlowRate.MEDIUM,
        threshold="5sigma",
    )
    instrument.opto_electronics.source.include_shot_noise = False
    digitizer = instrument.opto_electronics.digitizer
    digitizer.use_auto_range = False
    digitizer.set_channel_voltage_range("FSC", 99.99 * ureg.nanovolt, 100.5 * ureg.nanovolt)
    digitizer.set_channel_voltage_range("SSC", 99.99 * ureg.nanovolt, 115 * ureg.nanovolt)
    sample = instrument.fluidics.scatterer_collection
    minimum_diameter = cutoff_nm * ureg.nanometer
    exosomes = vesicles.exosome(
        concentration=5e15 * concentration_unit,
        minimum_diameter=minimum_diameter,
        maximum_diameter=maximum_diameter,
    )
    sample.add_population(exosomes)
    if include_lipoproteins:
        sampling = populations.GammaModel(number_of_samples=5000)
        vldl = lipoproteins.vldl(
            concentration=5e16 * concentration_unit,
            minimum_diameter=minimum_diameter,
            maximum_diameter=maximum_diameter,
            sampling_method=sampling,
        )
        if vldl.get_effective_concentration().magnitude > 0:
            sample.add_population(vldl)
    sample.dilute(30_000_000)
    record = instrument.run(run_time=10 * ureg.millisecond, random_state=42)
    peaks_by_sample[label] = record.peaks.get_flattened_dataframe()

# %%
# Compare forward and side scatter
# --------------------------------
# Each point is a triggered peak with positive height in both channels.

figure, axes = plt.subplots(2, 2, sharex=True, sharey=True, layout="constrained")
for axis, (label, peaks) in zip(axes.flat, peaks_by_sample.items()):
    positive = peaks[(peaks["FSC-H"] > 0) & (peaks["SSC-H"] > 0)]
    axis.scatter(positive["FSC-H"], positive["SSC-H"], s=8, alpha=0.6)
    axis.set(title=f"{label} ({len(positive)} peaks)", xscale="log", yscale="log")
figure.supxlabel("Forward-scatter peak height [ADC counts]")
figure.supylabel("Side-scatter peak height [ADC counts]")
plt.show()
