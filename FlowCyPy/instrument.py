"""Compose physically independent components into the acquisition chain."""

from dataclasses import dataclass, field
from .electronics import Photodiode, Amplifier, Digitizer
from .optics import Aperture, SingleModeFiber, PhotonicLantern, GaussianBeam, mode_parameters
from FlowCyPy.optics import Detector
from FlowCyPy import Optics, Electronics
from .digital_processing import DigitalProcessing, discriminator, peak_locator
from .units import ureg


class _ModalDetector(Detector):
    """Native channel carrying the mode metadata used by the scattering kernel."""


@dataclass(frozen=True, kw_only=True)
class Channel:
    """A named optical collector connected to one photodetector.

    Parameters
    ----------
    name : str
        Unique measurement column.
    collection : Aperture or SingleModeFiber
        Accepted angular range and optional spatial mode.
    detector : Photodiode
        Electrical conversion and noise parameters.
    optical_filter : optional
        Spectral filter used before the photodetector.
    signals : tuple of str
        Scatter and/or fluorescence for integrating collectors.
    """

    name: str
    collection: Aperture
    detector: Photodiode = field(default_factory=Photodiode)
    optical_filter: object = None
    signals: tuple = ("scatter",)

    def __post_init__(self):
        if (
            not isinstance(self.name, str)
            or not self.name.strip()
            or self.name.endswith(".field")
            or self.name in {"IncidentField", "Time", "Diameter", "Velocity", "RefractiveIndex", "MediumRefractiveIndex", "Csca", "x", "y", "CoreDiameter", "ShellThickness", "CoreRefractiveIndex", "ShellRefractiveIndex"}
        ):
            raise ValueError("Supply a nonempty channel name distinct from event properties.")
        if isinstance(self.collection, PhotonicLantern):
            raise ValueError("Expand a lantern with lantern.channels().")
        if isinstance(self.collection, SingleModeFiber) and tuple(self.signals) != ("scatter",):
            raise ValueError("Mode collection supports scatter only.")

    def build(self):
        """Bind the optical and electrical specifications into one acquisition channel."""
        optics = self.collection
        modal = isinstance(optics, SingleModeFiber)
        detector_type = _ModalDetector if modal else Detector
        native = detector_type(
            name=self.name,
            phi_angle=optics.angle,
            gamma_angle=optics.gamma_angle,
            numerical_aperture=optics.numerical_aperture,
            cache_numerical_aperture=optics.obscuration,
            sampling=optics.sampling,
            responsivity=self.detector.responsivity,
            dark_current=self.detector.dark_current,
            current_noise_density=self.detector.current_noise_density,
            bandwidth=self.detector.bandwidth,
            signals=self.signals,
            optical_filter=self.optical_filter,
        )
        if modal:
            native.mode_number, rotation = mode_parameters(mode=optics.mode)
            native.rotation = rotation * ureg.degree
        return native


@dataclass(frozen=True, kw_only=True)
class Configuration:
    """Reusable instrument components. Channels share amplifier and digitizer settings."""

    fluidics: object
    illumination: GaussianBeam
    channels: tuple
    processing: object = None
    amplifier: object = None
    digitizer: object = None
    analog_processing: tuple = ()

    def build(self):
        """Construct native fluidics, collection, acquisition and processing objects."""
        detectors = [channel.build() for channel in self.channels]
        if not detectors or len({detector.name for detector in detectors}) != len(detectors):
            raise ValueError("Provide at least one channel and unique channel names.")
        beam = self.illumination.build()
        amplifier = self.amplifier or Amplifier(gain=10 * ureg.volt / ureg.ampere, bandwidth=2 * ureg.MHz)
        digitizer = self.digitizer or Digitizer(bit_depth=14, sampling_rate=10 * ureg.MHz, use_auto_range=True)
        optics = Optics(detectors=detectors, source=beam)
        electronics = Electronics(amplifier=amplifier, digitizer=digitizer, analog_processing=list(self.analog_processing))
        processing = self.processing
        if processing is None:
            trigger = discriminator.DynamicWindow(trigger_channel=detectors[0].name, threshold="4sigma", pre_buffer=20, post_buffer=20, max_triggers=-1)
            locator = peak_locator.GlobalPeakLocator(compute_width=False)
            processing = DigitalProcessing(discriminator=trigger, peak_locator=locator)
        return self.fluidics.build(), optics, electronics, processing
