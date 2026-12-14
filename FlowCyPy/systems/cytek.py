"""Instrument configurations for Cytek."""

from TypedUnit import FlowRate, Power, Voltage
from FlowCyPy import digital_processing, opto_electronics
from FlowCyPy.flow_cytometer import FlowCytometer
from FlowCyPy.fluidics import SampleFlowRate, SheathFlowRate
from FlowCyPy.opto_electronics.laser import Laser
from FlowCyPy.systems._assembly import (
    ScatterChannel,
    ScatterSystem,
    assemble,
    preset_beam,
)
from FlowCyPy.units import ureg


def reference(
    *,
    sample_volume_flow: SampleFlowRate | FlowRate = SampleFlowRate.MEDIUM,
    sheath_volume_flow: SheathFlowRate | FlowRate = SheathFlowRate.DEFAULT,
    lasers: tuple[Laser, ...] | None = None,
    optical_power: Power | None = None,
    background_power: Power = 0 * ureg.watt,
    threshold: str | Voltage = "4sigma",
    include_shot_noise: bool = True,
    include_rin_noise: bool = True,
) -> FlowCytometer:
    """Build the Cytek bead comparison model with editable components.

    The forward detector collects through an annulus at 0 degrees. The side
    detector collects at 90 degrees and drives the trigger. Responsivities
    and noise densities are model settings from the Rosetta bead example.

    Parameters
    ----------
    sample_volume_flow, sheath_volume_flow : FlowRate or flow-rate preset
        Volumetric flow rates through the reference cell.
    lasers : sequence of Laser, optional
        Co-located excitation lines sharing the preset beam profile.
    optical_power, background_power : Power
        Laser power and constant background optical power for each channel.
    threshold : str or voltage quantity
        Trigger expression or absolute detector voltage.
    include_shot_noise, include_rin_noise : bool
        Enable the source's shot noise and relative intensity noise settings.

    Returns
    -------
    FlowCytometer
        A fresh acquisition chain and an empty sample collection.
    """
    source = preset_beam(
        lasers=lasers,
        waist_y=60 * ureg.micrometer,
        waist_z=10 * ureg.micrometer,
        wavelength=488 * ureg.nanometer,
        optical_power=optical_power,
        bandwidth=10 * ureg.megahertz,
        include_shot_noise=include_shot_noise,
        include_rin_noise=include_rin_noise,
        default_rin=-250 * ureg.dB_per_Hz,
    )

    amplifier = opto_electronics.Amplifier(
        gain=1 * ureg.volt / ureg.ampere,
        bandwidth=2 * ureg.megahertz,
    )

    digitizer = opto_electronics.Digitizer(
        sampling_rate=10 * ureg.megahertz,
        bit_depth=22,
        use_auto_range=False,
        output_signed_codes=True,
        channel_range_mode="shared",
    )

    # Fixed signed ranges used in FlowCyPy's Cytek bead comparison.
    digitizer.set_channel_voltage_range("FSC", -3 * ureg.microvolt, 3 * ureg.microvolt)
    digitizer.set_channel_voltage_range(
        "SSC", -16 * ureg.microvolt, 16 * ureg.microvolt
    )

    forward = opto_electronics.Detector(
        name="FSC",
        phi_angle=0 * ureg.degree,
        numerical_aperture=0.1,
        cache_numerical_aperture=0.04,
        responsivity=(1 / 6) * ureg.ampere / ureg.watt,
        bandwidth=10 * ureg.megahertz,
        dark_current=0 * ureg.picoampere,
        current_noise_density=1500 * ureg.femtoampere / ureg.sqrt_hertz,
    )

    side = opto_electronics.Detector(
        name="SSC",
        phi_angle=90 * ureg.degree,
        numerical_aperture=1.1,
        responsivity=1 * ureg.ampere / ureg.watt,
        bandwidth=10 * ureg.megahertz,
        dark_current=0 * ureg.picoampere,
        current_noise_density=225 * ureg.femtoampere / ureg.sqrt_hertz,
    )

    analog_processing = [
        opto_electronics.circuits.BesselLowPass(
            cutoff_frequency=2.3 * ureg.megahertz, order=2, gain=2
        ),
        opto_electronics.circuits.BaselineRestorationServo(
            time_constant=20 * ureg.microsecond, initialize_with_first_sample=False
        ),
    ]

    optics = opto_electronics.OptoElectronics(
        detectors=[forward, side],
        source=source,
        digitizer=digitizer,
        analog_processing=analog_processing,
        amplifier=amplifier,
    )

    discriminator = digital_processing.discriminator.DynamicWindow(
        trigger_channel="SSC",
        threshold=threshold,
        pre_buffer=1,
        post_buffer=1,
        max_triggers=-1,
    )

    peak_algo = digital_processing.peak_locator.GlobalPeakLocator(
        compute_width=False,
        compute_area=True,
        allow_negative_area=True,
        support=digital_processing.peak_locator.FullWindowSupport(),
        polarity="positive",
        height_mode="peak_to_baseline",
        baseline_mode="edge_mean",
    )

    processing = digital_processing.DigitalProcessing(
        discriminator=discriminator,
        peak_locator=peak_algo,
    )
    return assemble(
        sample_volume_flow=sample_volume_flow,
        sheath_volume_flow=sheath_volume_flow,
        opto_electronics=optics,
        digital_processing=processing,
        background_power=background_power,
    )


aurora = ScatterSystem(
    wavelength=405 * ureg.nanometer,
    channels=(
        ScatterChannel(
            name="SSC",
            numerical_aperture=1.2,
            sampling=900,
            phi_angle=90.0 * ureg.degree,
        ),
        ScatterChannel(
            name="FSC",
            numerical_aperture=0.16,
            sampling=700,
            phi_angle=0.0 * ureg.degree,
            cache_numerical_aperture=0.08,
        ),
    ),
)


northern_lights = ScatterSystem(
    wavelength=405 * ureg.nanometer,
    channels=(
        ScatterChannel(
            name="SSC",
            numerical_aperture=1.2,
            sampling=900,
            phi_angle=90.0 * ureg.degree,
        ),
    ),
)


imagestream_60x = ScatterSystem(
    wavelength=405 * ureg.nanometer,
    channels=(
        ScatterChannel(
            name="SSC",
            numerical_aperture=0.9,
            sampling=900,
            phi_angle=90.0 * ureg.degree,
        ),
    ),
)


cellstream_60x = ScatterSystem(
    wavelength=785 * ureg.nanometer,
    channels=(
        ScatterChannel(
            name="SSC",
            numerical_aperture=0.9,
            sampling=900,
            phi_angle=90.0 * ureg.degree,
        ),
    ),
)
