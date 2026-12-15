"""
Assemble a flow cytometer from components
=========================================

Build the flow cell, illumination, collection optics and acquisition electronics
individually. Compare both analog channels and inspect the peak heights
retained by the side-scatter trigger.
"""

import matplotlib.pyplot as plt
from FlowCyPy.units import ureg
from FlowCyPy.fluidics import (
    Fluidics,
    FlowCell,
    ScattererCollection,
    populations,
    SampleFlowRate,
    SheathFlowRate,
)
from FlowCyPy.fluidics import distributions
from FlowCyPy.opto_electronics import (
    Detector,
    Digitizer,
    OptoElectronics,
    Amplifier,
    source,
    circuits,
)
from FlowCyPy.digital_processing import (
    DigitalProcessing,
    peak_locator,
    discriminator,
)
from FlowCyPy import FlowCytometer


# %%
# Step 1: Define Flow Cell and Fluidics
# -------------------------------------


flow_cell = FlowCell(
    sample_volume_flow=SampleFlowRate.MEDIUM.value,
    sheath_volume_flow=SheathFlowRate.MEDIUM.value,
    width=400 * ureg.micrometer,
    height=150 * ureg.micrometer,
)

scatterer_collection = ScattererCollection()

medium_refractive_index = distributions.Delta(1.33)

diameter_dist = distributions.RosinRammler(
    scale=200 * ureg.nanometer,
    shape=10,
)

ri_dist = distributions.Normal(
    mean=1.44,
    standard_deviation=0.002,
    low_cutoff=1.33,
)

sampling_method = populations.ExplicitModel()

population_0 = populations.SpherePopulation(
    name="Pop 0",
    medium_refractive_index=medium_refractive_index,
    concentration=1e10 * ureg.particle / ureg.milliliter,
    diameter=diameter_dist,
    refractive_index=ri_dist,
    sampling_method=sampling_method,
)


diameter_dist = distributions.RosinRammler(
    scale=30 * ureg.nanometer,
    shape=50,
)

ri_dist = distributions.Normal(
    mean=1.44,
    standard_deviation=0.002,
    low_cutoff=1.33,
)

gamma_sampling = populations.GammaModel(number_of_samples=5_000)
population_1 = populations.SpherePopulation(
    name="Pop 1",
    medium_refractive_index=medium_refractive_index,
    concentration=5e11 * ureg.particle / ureg.milliliter,
    diameter=diameter_dist,
    refractive_index=ri_dist,
    sampling_method=gamma_sampling,
)

scatterer_collection.add_population(population_0, population_1)

scatterer_collection.dilute(factor=80)

fluidics = Fluidics(scatterer_collection=scatterer_collection, flow_cell=flow_cell)

# %%
# Step 2: Define Optical Subsystem
# --------------------------------

baseline_restoration = circuits.BaselineRestorationServo(time_constant=100 * ureg.microsecond)
low_pass_filter = circuits.BesselLowPass(cutoff_frequency=2 * ureg.megahertz, order=4, gain=2)
analog_processing = [baseline_restoration, low_pass_filter]

source = source.Gaussian(
    waist_z=10e-6 * ureg.meter,  # Beam waist along flow direction (z-axis)
    waist_y=60e-6 * ureg.meter,
    wavelength=405 * ureg.nanometer,
    optical_power=200 * ureg.milliwatt,
    rin=-140 * ureg.dB_per_Hz,
    bandwidth=10 * ureg.megahertz,
)

side_detector = Detector(
    name="side",
    phi_angle=90 * ureg.degree,
    numerical_aperture=1.1,
    responsivity=1 * ureg.ampere / ureg.watt,
)
forward_detector = Detector(
    name="forward",
    phi_angle=0 * ureg.degree,
    numerical_aperture=0.3,
    cache_numerical_aperture=0.1,
    responsivity=1 * ureg.ampere / ureg.watt,
)
detectors = [side_detector, forward_detector]

digitizer = Digitizer(
    sampling_rate=60 * ureg.megahertz,
    bit_depth=14,
    use_auto_range=True,
    channel_range_mode="shared",
)

amplifier = Amplifier(
    gain=10 * ureg.volt / ureg.ampere,
    bandwidth=10 * ureg.megahertz,
    voltage_noise_density=0.0 * ureg.nanovolt / ureg.sqrt_hertz,
    current_noise_density=0.0 * ureg.femtoampere / ureg.sqrt_hertz,
)

opto_electronics = OptoElectronics(
    digitizer=digitizer,
    detectors=detectors,
    source=source,
    amplifier=amplifier,
    analog_processing=analog_processing,
)


# %%
# Step 3: Signal Processing Configuration
# ---------------------------------------

triggering = discriminator.FixedWindow(
    trigger_channel="side",
    threshold="4sigma",
    pre_buffer=40,
    post_buffer=40,
    max_triggers=-1,
)

peak_algo = peak_locator.GlobalPeakLocator()

digital_processing = DigitalProcessing(
    discriminator=triggering,
    peak_locator=peak_algo,
)

# %%
# Step 4: Run Simulation
# ----------------------

cytometer = FlowCytometer(
    fluidics=fluidics,
    opto_electronics=opto_electronics,
    digital_processing=digital_processing,
    background_power=0.001 * ureg.milliwatt,
)

run_record = cytometer.run(run_time=1 * ureg.millisecond, random_state=42)


# %%
# Compare the two detectors on the same recorded windows.


analog = run_record.signal.analog
time = analog["Time"].m_as("us")
peaks = run_record.peaks.get_flattened_dataframe()
figure, (left, right) = plt.subplots(1, 2, figsize=(10, 4), layout="constrained")
for channel, color in zip(("forward", "side"), ("#007d79", "#c55520")):
    left.plot(time[time < 100], analog[channel].m_as("uV")[time < 100], label=channel, color=color)
left.set(title="First 100 µs", xlabel="Time (µs)", ylabel="Analog voltage (µV)")
left.legend(frameon=False)
right.scatter(peaks["forward-H"], peaks["side-H"], s=15, alpha=0.6, color="#007d79")
right.set(
    title=f"{len(peaks)} recorded peak pairs",
    xlabel="Forward height (counts)",
    ylabel="Side height (counts)",
)
plt.show()
